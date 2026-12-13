export type ScheduleCategory = "main" | "beach" | "night";

export interface Highlight {
  time: string;
  text: string;
}

export interface ScheduleItem {
  id: string;
  durationMin: number;
  delayMin: number;
  time: string;
  title: string;
  place: string;
  category: ScheduleCategory;
  desc: string;
}

export interface Zone {
  code: string;
  tag: string;
  name: string;
  desc: string;
  items: string[];
  /** [longitudine, latitudine] — poziție orientativă pentru harta MapLibre */
  coords: [number, number];
}

export interface GuideData {
  answers: Record<string, string>;
  defaultAnswer: string;
}

export interface FestivalData {
  highlights: Highlight[];
  schedule: ScheduleItem[];
  zones: Zone[];
  guide: GuideData;
}
