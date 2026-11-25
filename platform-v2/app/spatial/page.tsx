import { SpatialClient } from "@/components/atlas/ClientViews";
import { titikAtlasData } from "@/lib/gold/atlas";
import { gmtiPlaces } from "@/lib/gold/gmti";
import { titikAtlas, titikGmti, type SpatialPoint } from "@/lib/spatial";

export const dynamic = "force-dynamic";

export default async function Page() {
  const [sumber, gmti] = await Promise.all([titikAtlasData(), gmtiPlaces()]);
  const points: SpatialPoint[] = [...titikAtlas(sumber), ...titikGmti(gmti)];
  return <SpatialClient points={points} />;
}
