import type { Metadata, Viewport } from "next";
import "@fontsource-variable/archivo/wdth.css";
import "./profile.css";

const about = "Once a physicist, a senior researcher in semiconductors and a software engineer. Now a proprietary trader in New York, and the maker of Signal Agent, which looks for new technologies and startups.";
export const metadata: Metadata = {
  metadataBase: new URL("https://www.byeonggeon.com"), title: "Byeonggeon Kim", description: about, alternates: { canonical: "/" },
  openGraph: { title: "Byeonggeon Kim", description: about, type: "profile", url: "/" },
};
export const viewport: Viewport = { themeColor: "#ffffff", colorScheme: "light" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
