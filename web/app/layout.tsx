import "./style.css";
import "./studio.css";
import "./analytics.css";
export const metadata = {
  title: "MatchLens · Match centre",
  icons: { icon: "/lens.svg" },
  description: "Explore local football matches and tactical replays.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
