import "@fontsource-variable/geist/index.css";
export const metadata = {
  title: "MiDAS",
  description: "Paper-only quantitative research that shows its evidence.",
};
export const viewport = {width: "device-width", initialScale: 1, themeColor: "#070b09"};
// Applied before first paint so the saved theme never flashes.
const boot = `try{var d=document.documentElement;d.dataset.theme=localStorage.getItem("midas-theme")==="light"?"light":"dark";d.dataset.level=localStorage.getItem("midas-level")||"simple"}catch(e){}`;
export default function RootLayout({ children }) {
  return (
    <html lang="en" data-theme="dark" data-level="simple" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{__html: boot}} /></head>
      <body>{children}</body>
    </html>
  );
}
