import type { ReactNode } from "react";
import BackgroundCanvas from "@/components/background/BackgroundCanvas";
import { ActiveNavProvider } from "@/components/layout/ActiveNavProvider";
import BottomBar from "@/components/layout/BottomBar";
import MobileHeader from "@/components/layout/MobileHeader";
import Sidebar from "@/components/layout/Sidebar";

export default function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="public-app">
      <BackgroundCanvas />
      <ActiveNavProvider>
        <Sidebar />
        <MobileHeader />
        <main className="main-content">{children}</main>
        <BottomBar />
      </ActiveNavProvider>
    </div>
  );
}
