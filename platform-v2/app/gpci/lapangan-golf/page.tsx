import { GolfClient } from "@/components/atlas/ClientViews";
import { golfData } from "@/lib/gold/atlas";

export const dynamic = "force-dynamic";

export default async function Page() {
  return <GolfClient courses={await golfData()} />;
}
