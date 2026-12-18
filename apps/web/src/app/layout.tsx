import "./globals.css";

export const metadata = {
  title: "FinGuard",
  description: "Accounts payable compliance and reconciliation copilot",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
