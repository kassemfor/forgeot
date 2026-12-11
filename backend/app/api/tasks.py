"""Module 10: Backlog Generation, 11-Domain Skills Matrix, Task Allocation, Code Reviews & 8-Stage Traceability."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.rbac import Permission
from ..db.models import (
    ArchitectureComponent,
    ArchitectureDecisionRecord,
    CodeReview,
    DefectItem,
    DevTask,
    OrgMembership,
    Requirement,
    SkillProfile,
    TestRunRecord,
    TraceabilityLink,
    User,
)
from ..db.session import get_db
from ..services.bootstrap import record_audit
from .deps import AuthContext, authorize_project, get_current_auth

router = APIRouter(tags=["tasks, skills & traceability"])

SKILL_DOMAINS = [
    "python",
    "linux",
    "tcp_ip",
    "networking",
    "modbus",
    "rs485",
    "industrial_automation",
    "database_engineering",
    "api_development",
    "testing",
    "devops",
]


class SkillUpdateRequest(BaseModel):
    user_id: str
    skills: dict[str, int]
    max_concurrent_tasks: int = Field(default=5, ge=1, le=20)


class GenerateTasksRequest(BaseModel):
    component_ids: list[str] = Field(default_factory=list)
    auto_assign: bool = True


class TaskCreateRequest(BaseModel):
    component_id: str | None = None
    task_code: str = Field(min_length=2, max_length=64)
    hierarchy_level: str = "task"
    title: str = Field(min_length=2, max_length=255)
    description: str = ""
    technical_objective: str = ""
    assigned_to: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    priority: str = "medium"
    estimated_hours: float = 4.0
    acceptance_criteria: str = ""
    test_cases: list[str] = Field(default_factory=list)
    doc_requirements: str = ""


class TaskUpdateRequest(BaseModel):
    status: str | None = None
    assigned_to: str | None = None
    review_status: str | None = None


class CodeReviewCreateRequest(BaseModel):
    task_id: str
    branch_name: str = "main"
    commit_sha: str = ""
    pr_number: int | None = None
    diff_summary: str = ""


class CodeReviewDecideRequest(BaseModel):
    status: str  # approved | changes_requested
    comment: str = ""


class DefectCreateRequest(BaseModel):
    task_id: str | None = None
    title: str
    severity: str = "medium"
    description: str = ""


def _infer_skills_from_component(comp: ArchitectureComponent) -> list[str]:
    text = f"{comp.name} {comp.technical_responsibility} {comp.technology}".lower()
    inferred = ["python", "testing"]
    if "modbus" in text:
        inferred.append("modbus")
    if "rs-485" in text or "rs485" in text or "rtu" in text:
        inferred.append("rs485")
    if "linux" in text or "ubuntu" in text:
        inferred.append("linux")
    if "network" in text or "tcp" in text or "vlan" in text:
        inferred.extend(["tcp_ip", "networking"])
    if "plc" in text or "factory" in text or "sensor" in text or "pump" in text:
        inferred.append("industrial_automation")
    if "api" in text or "fastapi" in text:
        inferred.append("api_development")
    if "db" in text or "postgres" in text or "sql" in text:
        inferred.append("database_engineering")
    if "docker" in text or "deploy" in text or "edge" in text:
        inferred.append("devops")
    return sorted(set(inferred))


@router.get("/tasks/skill-domains")
async def get_skill_domains() -> list[str]:
    return SKILL_DOMAINS


@router.get("/projects/{project_id}/skills-matrix")
async def get_skills_matrix(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    project, _ = await authorize_project(project_id, auth, db, Permission.TASK_READ)
    mem_res = await db.execute(
        select(OrgMembership, User)
        .join(User, User.id == OrgMembership.user_id)
        .where(OrgMembership.org_id == project.org_id)
    )
    prof_res = await db.execute(select(SkillProfile).where(SkillProfile.org_id == project.org_id))
    profiles = {p.user_id: p for p in prof_res.scalars().all()}

    tasks = (await db.execute(select(DevTask).where(DevTask.project_id == project_id))).scalars().all()
    load_map: dict[str, int] = {}
    for t in tasks:
        if t.assigned_to and t.status != "done":
            load_map[t.assigned_to] = load_map.get(t.assigned_to, 0) + 1

    out = []
    for mem, usr in mem_res.all():
        prof = profiles.get(usr.id)
        out.append(
            {
                "user_id": usr.id,
                "full_name": usr.full_name,
                "email": usr.email,
                "role": mem.role,
                "skills": prof.skills_json if prof else {k: 3 for k in SKILL_DOMAINS},
                "max_concurrent_tasks": prof.max_concurrent_tasks if prof else 5,
                "active_task_count": load_map.get(usr.id, 0),
            }
        )
    return out


@router.put("/projects/{project_id}/skills-matrix")
async def upsert_skill_profile(
    project_id: str,
    payload: SkillUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.TASK_ALLOCATE)
    res = await db.execute(
        select(SkillProfile).where(
            SkillProfile.org_id == project.org_id,
            SkillProfile.user_id == payload.user_id,
        )
    )
    prof = res.scalar_one_or_none()
    normalized = {k: max(1, min(5, int(payload.skills.get(k, 3)))) for k in SKILL_DOMAINS}
    if prof is None:
        prof = SkillProfile(
            org_id=project.org_id,
            user_id=payload.user_id,
            skills_json=normalized,
            max_concurrent_tasks=payload.max_concurrent_tasks,
        )
        db.add(prof)
    else:
        prof.skills_json = normalized
        prof.max_concurrent_tasks = payload.max_concurrent_tasks
    await db.commit()
    return {"user_id": payload.user_id, "skills": normalized, "max_concurrent_tasks": prof.max_concurrent_tasks}


@router.get("/projects/{project_id}/tasks")
async def list_tasks(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.TASK_READ)
    res = await db.execute(
        select(DevTask).where(DevTask.project_id == project_id).order_by(DevTask.task_code.asc())
    )
    return [
        {
            "id": t.id,
            "component_id": t.component_id,
            "task_code": t.task_code,
            "hierarchy_level": t.hierarchy_level,
            "title": t.title,
            "description": t.description,
            "technical_objective": t.technical_objective,
            "assigned_to": t.assigned_to,
            "required_skills": t.required_skills_json,
            "priority": t.priority,
            "estimated_hours": t.estimated_hours,
            "dependencies": t.dependencies_json,
            "acceptance_criteria": t.acceptance_criteria,
            "test_cases": t.test_cases_json,
            "doc_requirements": t.doc_requirements,
            "repo_reference": t.repo_reference,
            "status": t.status,
            "review_status": t.review_status,
            "github_issue_number": t.github_issue_number,
        }
        for t in res.scalars().all()
    ]


@router.post("/projects/{project_id}/tasks/generate-from-architecture", status_code=status.HTTP_201_CREATED)
async def generate_tasks_from_architecture(
    project_id: str,
    payload: GenerateTasksRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Decompose approved Architecture Components into structured backlog tasks and auto-allocate by skill & workload."""
    project, _ = await authorize_project(project_id, auth, db, Permission.TASK_ALLOCATE)
    cq = select(ArchitectureComponent).where(ArchitectureComponent.project_id == project_id)
    if payload.component_ids:
        cq = cq.where(ArchitectureComponent.id.in_(payload.component_ids))
    comps = (await db.execute(cq)).scalars().all()
    if not comps:
        raise HTTPException(status_code=400, detail="No architecture components found to generate tasks from")

    # Fetch candidate developers and skills
    prof_res = await db.execute(select(SkillProfile).where(SkillProfile.org_id == project.org_id))
    profiles = (await db.execute(select(SkillProfile).where(SkillProfile.org_id == project.org_id))).scalars().all()
    existing_tasks = (await db.execute(select(DevTask).where(DevTask.project_id == project_id))).scalars().all()
    workload: dict[str, int] = {}
    for et in existing_tasks:
        if et.assigned_to and et.status != "done":
            workload[et.assigned_to] = workload.get(et.assigned_to, 0) + 1

    def pick_best_dev(req_skills: list[str]) -> str | None:
        if not payload.auto_assign or not profiles:
            return None
        best_uid = None
        best_score = -999.0
        for prof in profiles:
            cur_load = workload.get(prof.user_id, 0)
            if cur_load >= prof.max_concurrent_tasks:
                continue
            skill_sum = sum(prof.skills_json.get(s, 1) for s in req_skills) / max(len(req_skills), 1)
            score = skill_sum * 2.0 - cur_load * 0.75
            if score > best_score:
                best_score = score
                best_uid = prof.user_id
        if best_uid:
            workload[best_uid] = workload.get(best_uid, 0) + 1
        return best_uid

    created: list[dict[str, Any]] = []
    seq = len(existing_tasks) + 1
    for comp in comps:
        req_skills = _infer_skills_from_component(comp)
        task_specs = [
            (
                f"Implement {comp.name} Core Module",
                f"Implement service logic & contracts for {comp.code} ({comp.name}).",
                comp.technical_responsibility or f"Deliver {comp.name} interfaces and data validation.",
                6.0,
                "high",
            ),
            (
                f"Write Automated Tests & Docs for {comp.name}",
                f"Create pytest unit/integration coverage and technical reference docs for {comp.code}.",
                comp.test_requirements or f"Validate all interfaces and edge cases for {comp.name}.",
                3.5,
                "medium",
            ),
        ]
        for title, desc, obj, hrs, prio in task_specs:
            assignee = pick_best_dev(req_skills)
            t = DevTask(
                org_id=project.org_id,
                project_id=project_id,
                component_id=comp.id,
                task_code=f"TSK-{seq:03d}",
                hierarchy_level="task",
                title=title,
                description=desc,
                technical_objective=obj,
                assigned_to=assignee,
                required_skills_json=req_skills,
                priority=prio,
                estimated_hours=hrs,
                acceptance_criteria=comp.acceptance_criteria or "All tests pass and peer code review approved.",
                test_cases_json=[f"test_{comp.code.lower()}_contract", f"test_{comp.code.lower()}_error_handling"],
                doc_requirements=f"Update module docstring and contracts/{comp.code.lower()}.schema.json",
                repo_reference=project.github_repo or "local-workspace",
                status="assigned" if assignee else "backlog",
            )
            db.add(t)
            await db.flush()
            db.add(
                TraceabilityLink(
                    org_id=project.org_id,
                    project_id=project_id,
                    source_type="component",
                    source_id=comp.id,
                    target_type="task",
                    target_id=t.id,
                    relationship="decomposes_into",
                )
            )
            created.append({"id": t.id, "task_code": t.task_code, "title": t.title, "assigned_to": t.assigned_to})
            seq += 1

    await record_audit(
        db,
        action="tasks.generated_from_architecture",
        resource_type="project",
        resource_id=project_id,
        org_id=project.org_id,
        project_id=project_id,
        user_id=auth.user.id,
        details={"tasks_created": len(created)},
    )
    await db.commit()
    return {"created_count": len(created), "tasks": created}


@router.post("/projects/{project_id}/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(
    project_id: str,
    payload: TaskCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.TASK_WORK)
    t = DevTask(
        org_id=project.org_id,
        project_id=project_id,
        component_id=payload.component_id,
        task_code=payload.task_code.strip(),
        hierarchy_level=payload.hierarchy_level,
        title=payload.title.strip(),
        description=payload.description,
        technical_objective=payload.technical_objective,
        assigned_to=payload.assigned_to,
        required_skills_json=payload.required_skills,
        priority=payload.priority,
        estimated_hours=payload.estimated_hours,
        acceptance_criteria=payload.acceptance_criteria,
        test_cases_json=payload.test_cases,
        doc_requirements=payload.doc_requirements,
        status="assigned" if payload.assigned_to else "backlog",
    )
    db.add(t)
    await db.flush()
    if payload.component_id:
        db.add(
            TraceabilityLink(
                org_id=project.org_id,
                project_id=project_id,
                source_type="component",
                source_id=payload.component_id,
                target_type="task",
                target_id=t.id,
                relationship="decomposes_into",
            )
        )
    await db.commit()
    return {"id": t.id, "task_code": t.task_code, "title": t.title, "status": t.status}


@router.patch("/tasks/{task_id}")
async def update_task(
    task_id: str,
    payload: TaskUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(DevTask).where(DevTask.id == task_id))
    t = res.scalar_one_or_none()
    if t is None:
        raise HTTPException(status_code=404, detail="Task not found")
    perm = Permission.TASK_ALLOCATE if payload.assigned_to is not None else Permission.TASK_WORK
    await authorize_project(t.project_id, auth, db, perm)
    if payload.status:
        t.status = payload.status
    if payload.assigned_to is not None:
        t.assigned_to = payload.assigned_to
    if payload.review_status:
        t.review_status = payload.review_status
    await db.commit()
    return {"id": t.id, "status": t.status, "assigned_to": t.assigned_to, "review_status": t.review_status}


@router.get("/projects/{project_id}/reviews")
async def list_code_reviews(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.TASK_READ)
    res = await db.execute(
        select(CodeReview).where(CodeReview.project_id == project_id).order_by(CodeReview.created_at.desc())
    )
    return [
        {
            "id": r.id,
            "task_id": r.task_id,
            "author_id": r.author_id,
            "reviewer_id": r.reviewer_id,
            "branch_name": r.branch_name,
            "commit_sha": r.commit_sha,
            "pr_number": r.pr_number,
            "diff_summary": r.diff_summary,
            "comments": r.comments_json,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in res.scalars().all()
    ]


@router.post("/projects/{project_id}/reviews", status_code=status.HTTP_201_CREATED)
async def create_code_review(
    project_id: str,
    payload: CodeReviewCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.TASK_WORK)
    rev = CodeReview(
        org_id=project.org_id,
        project_id=project_id,
        task_id=payload.task_id,
        author_id=auth.user.id,
        branch_name=payload.branch_name,
        commit_sha=payload.commit_sha,
        pr_number=payload.pr_number,
        diff_summary=payload.diff_summary,
    )
    db.add(rev)
    await db.flush()
    db.add(
        TraceabilityLink(
            org_id=project.org_id,
            project_id=project_id,
            source_type="task",
            source_id=payload.task_id,
            target_type="pull_request",
            target_id=rev.id,
            relationship="reviewed_in",
        )
    )
    await db.commit()
    return {"id": rev.id, "task_id": rev.task_id, "status": rev.status}


@router.post("/reviews/{review_id}/decide")
async def decide_code_review(
    review_id: str,
    payload: CodeReviewDecideRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await db.execute(select(CodeReview).where(CodeReview.id == review_id))
    rev = res.scalar_one_or_none()
    if rev is None:
        raise HTTPException(status_code=404, detail="Review not found")
    await authorize_project(rev.project_id, auth, db, Permission.REVIEW_APPROVE)
    rev.status = payload.status
    rev.reviewer_id = auth.user.id
    if payload.comment:
        rev.comments_json = [*rev.comments_json, {"author": auth.user.email, "comment": payload.comment}]

    t_res = await db.execute(select(DevTask).where(DevTask.id == rev.task_id))
    task = t_res.scalar_one_or_none()
    if task:
        task.review_status = payload.status
        if payload.status == "approved":
            task.status = "done"

    await db.commit()
    return {"id": rev.id, "status": rev.status, "task_status": task.status if task else None}


@router.get("/projects/{project_id}/defects")
async def list_defects(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    await authorize_project(project_id, auth, db, Permission.TASK_READ)
    res = await db.execute(select(DefectItem).where(DefectItem.project_id == project_id))
    return [
        {
            "id": d.id,
            "task_id": d.task_id,
            "title": d.title,
            "severity": d.severity,
            "status": d.status,
            "description": d.description,
        }
        for d in res.scalars().all()
    ]


@router.post("/projects/{project_id}/defects", status_code=status.HTTP_201_CREATED)
async def create_defect(
    project_id: str,
    payload: DefectCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.TASK_WORK)
    d = DefectItem(
        org_id=project.org_id,
        project_id=project_id,
        task_id=payload.task_id,
        title=payload.title,
        severity=payload.severity,
        description=payload.description,
        reported_by=auth.user.id,
    )
    db.add(d)
    await db.commit()
    return {"id": d.id, "title": d.title, "severity": d.severity, "status": d.status}


@router.post("/projects/{project_id}/test-runs", status_code=status.HTTP_201_CREATED)
async def record_test_run(
    project_id: str,
    suite_name: str,
    test_type: str = "unit",
    total_tests: int = 1,
    passed_tests: int = 1,
    failed_tests: int = 0,
    duration_ms: float = 10.0,
    component_id: str | None = None,
    output_log: str = "",
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    project, _ = await authorize_project(project_id, auth, db, Permission.CODE_EXECUTE)
    rec = TestRunRecord(
        org_id=project.org_id,
        project_id=project_id,
        suite_name=suite_name,
        test_type=test_type,
        total_tests=total_tests,
        passed_tests=passed_tests,
        failed_tests=failed_tests,
        duration_ms=duration_ms,
        status="passed" if failed_tests == 0 else "failed",
        output_log=output_log,
        component_id=component_id,
    )
    db.add(rec)
    await db.flush()
    if component_id:
        db.add(
            TraceabilityLink(
                org_id=project.org_id,
                project_id=project_id,
                source_type="component",
                source_id=component_id,
                target_type="test_run",
                target_id=rec.id,
                relationship="verified_by",
            )
        )
    await db.commit()
    return {"id": rec.id, "status": rec.status, "passed_tests": passed_tests, "failed_tests": failed_tests}


@router.get("/projects/{project_id}/traceability")
async def get_traceability_matrix(
    project_id: str,
    auth: AuthContext = Depends(get_current_auth),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Compute live 8-stage traceability matrix (Requirements -> ADRs -> Components -> Tasks -> Reviews -> Tests)."""
    await authorize_project(project_id, auth, db, Permission.PROJECT_READ)
    reqs = (await db.execute(select(Requirement).where(Requirement.project_id == project_id))).scalars().all()
    adrs = (await db.execute(select(ArchitectureDecisionRecord).where(ArchitectureDecisionRecord.project_id == project_id))).scalars().all()
    comps = (await db.execute(select(ArchitectureComponent).where(ArchitectureComponent.project_id == project_id))).scalars().all()
    tasks = (await db.execute(select(DevTask).where(DevTask.project_id == project_id))).scalars().all()
    reviews = (await db.execute(select(CodeReview).where(CodeReview.project_id == project_id))).scalars().all()
    tests = (await db.execute(select(TestRunRecord).where(TestRunRecord.project_id == project_id))).scalars().all()
    links = (await db.execute(select(TraceabilityLink).where(TraceabilityLink.project_id == project_id))).scalars().all()

    matrix_rows: list[dict[str, Any]] = []
    for req in reqs:
        linked_comp_ids = [l.target_id for l in links if l.source_type == "requirement" and l.source_id == req.id and l.target_type == "component"]
        linked_adr_ids = [l.target_id for l in links if l.source_type == "requirement" and l.source_id == req.id and l.target_type == "adr"]
        comp_tasks = [t for t in tasks if t.component_id in linked_comp_ids]
        done_tasks = [t for t in comp_tasks if t.status == "done"]
        comp_tests = [tr for tr in tests if tr.component_id in linked_comp_ids]
        passed_all = bool(comp_tests) and all(tr.status == "passed" for tr in comp_tests)

        if not linked_comp_ids:
            coverage_state = "unallocated"
        elif comp_tasks and len(done_tasks) == len(comp_tasks) and passed_all:
            coverage_state = "verified"
        elif comp_tasks:
            coverage_state = "in_progress"
        else:
            coverage_state = "at_risk"

        matrix_rows.append(
            {
                "requirement_id": req.id,
                "requirement_code": req.code,
                "title": req.title,
                "adr_count": len(linked_adr_ids),
                "component_count": len(linked_comp_ids),
                "task_count": len(comp_tasks),
                "tasks_done": len(done_tasks),
                "test_runs": len(comp_tests),
                "coverage_state": coverage_state,
            }
        )

    return {
        "summary": {
            "requirements": len(reqs),
            "adrs": len(adrs),
            "components": len(comps),
            "tasks": len(tasks),
            "tasks_done": sum(1 for t in tasks if t.status == "done"),
            "reviews_approved": sum(1 for r in reviews if r.status == "approved"),
            "tests_passed": sum(1 for tr in tests if tr.status == "passed"),
            "links_total": len(links),
        },
        "links": [
            {
                "id": l.id,
                "source_type": l.source_type,
                "source_id": l.source_id,
                "target_type": l.target_type,
                "target_id": l.target_id,
                "relationship": l.relationship,
            }
            for l in links
        ],
        "requirements_matrix": matrix_rows,
    }
