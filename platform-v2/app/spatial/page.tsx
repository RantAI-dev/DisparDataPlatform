import { SpatialClient } from "@/components/atlas/ClientViews";
import { titikAtlasData } from "@/lib/gold/atlas";
import { titikAtlas, titikGmti, type SpatialPoint } from "@/lib/spatial";

export const dynamic = "force-dynamic";

export default async function Page() {
  const sumber = await titikAtlasData();
  const points: SpatialPoint[] = [...titikAtlas(sumber), ...titikGmti()];
  return <SpatialClient points={points} />;
}
