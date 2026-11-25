import { GciClient } from "@/components/atlas/ClientViews";
import { gciData } from "@/lib/gold/atlas";

export const dynamic = "force-dynamic";

export default async function Page() {
  const { restaurants } = await gciData();
  return <GciClient restaurants={restaurants} />;
}
