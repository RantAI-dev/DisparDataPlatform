/**
 * DKI Jakarta golf courses and driving ranges.
 *
 * Locations sourced from the OpenStreetMap Overpass API (leisure=golf_course
 * in the DKI bbox). Course details (holes, par, designer, year, type) are
 * cross-referenced from public golf guides — Wanderlog, What's New
 * Indonesia, Deemples Golf, GolfLux, Top100GolfCourses, and each course's
 * own website. Entries outside DKI Jakarta administrative boundaries
 * (Bintaro, Pondok Cabe, Pangkalan Jati Depok, Jagorawi, etc.) are omitted
 * per the same scoping rule as the restaurant directory.
 */

export type GolfCourse = {
  id: string;
  name: string;
  /** Full 9/18/27/45-hole course vs Driving Range vs Topgolf-style entertainment. */
  kind: "Course" | "Driving Range" | "Topgolf";
  /** Total playable holes. Undefined for ranges. */
  holes?: number;
  /** Course par; undefined for ranges or unknown. */
  par?: number;
  /** Course designer if notable (Jack Nicklaus, RTJ Jr., etc.). */
  designer?: string;
  /** Year founded. */
  established?: number;
  /** Access policy. */
  membership?: "Public" | "Semi-private" | "Members" | "Resort";
  city: string;
  area: string;
  address?: string;
  lat: number;
  lng: number;
  website?: string;
  description?: string;
  highlights: string[];
  sources: { label: string; url: string }[];
};

const OSM = (id: string) => ({
  label: "OpenStreetMap — © OSM contributors",
  url: `https://www.openstreetmap.org/${id}`,
});
const WNI = {
  label: "What's New Indonesia — Best Golf Courses Jakarta",
  url: "https://whatsnewindonesia.com/jakarta/ultimate-guide/service/best-golf-courses-jakarta-and-surrounding-area",
};
const GOLFLUX = {
  label: "GolfLux — Best Golf Courses in Jakarta",
  url: "https://www.golflux.com/best-golf-courses-in-jakarta/",
};
const DEEMPLES = {
  label: "Deemples Golf — Best Golf Courses in Jakarta",
  url: "https://deemples.com/blog/the-best-golf-courses-in-jakarta-indonesia",
};
const LEADING = {
  label: "Leading Courses — Top 10 Golf Courses in Jakarta",
  url: "https://www.leadingcourses.com/region/asia+indonesia+java+jakarta/top",
};

export function golfMapsUrl(g: GolfCourse): string {
  if (g.lat != null && g.lng != null) {
    return `https://www.google.com/maps/search/?api=1&query=${g.lat},${g.lng}`;
  }
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(
    `${g.name} ${g.address ?? "Jakarta"}`
  )}`;
}

export function golfMapsEmbedUrl(g: GolfCourse): string {
  if (g.lat != null && g.lng != null) {
    return `https://www.google.com/maps?q=${g.lat},${g.lng}&hl=en&z=15&output=embed`;
  }
  return `https://www.google.com/maps?q=${encodeURIComponent(
    `${g.name} ${g.address ?? "Jakarta"}`
  )}&hl=en&z=14&output=embed`;
}
