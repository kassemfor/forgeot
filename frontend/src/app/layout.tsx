import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ForgeOT – Industrial Software, Network & OT Engineering Workbench",
  description:
    "Unified enterprise engineering platform for industrial Python development, Linux labs, OT networking, Modbus TCP/RTU, virtual factories, architecture decomposition, and secure edge gateways.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="antialiased min-h-screen">{children}</body>
    </html>
  );
}
