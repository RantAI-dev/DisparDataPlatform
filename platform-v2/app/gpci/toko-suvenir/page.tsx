import { SouvenirClient } from "@/components/atlas/ClientViews";
import { souvenirData } from "@/lib/gold/atlas";

export const dynamic = "force-dynamic";

export default async function Page() {
  return <SouvenirClient shops={await souvenirData()} />;
}
