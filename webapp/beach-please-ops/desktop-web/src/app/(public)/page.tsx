import GuideSection from "@/components/sections/GuideSection";
import HeroSection from "@/components/sections/HeroSection";
import ScheduleSection from "@/components/sections/ScheduleSection";
import ZonesSection from "@/components/sections/ZonesSection";
import { getFestivalData } from "@/lib/api";

export default async function HomePage() {
  const data = await getFestivalData();

  return (
    <div className="content-container">
      <HeroSection highlights={data.highlights} />
      <ScheduleSection schedule={data.schedule} />
      <GuideSection guide={data.guide} />
      <ZonesSection zones={data.zones} />
    </div>
  );
}
