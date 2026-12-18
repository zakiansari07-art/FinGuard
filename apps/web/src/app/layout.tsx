import "./globals.css";

export const metadata = {
  title: "FinGuard | Invoice workspace",
  description: "Evidence-led accounts payable compliance and reconciliation for Indian SMEs.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
