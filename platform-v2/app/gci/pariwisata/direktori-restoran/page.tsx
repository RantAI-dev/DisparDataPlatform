import { DirektoriClient } from "@/components/atlas/ClientViews";
import { direktoriData } from "@/lib/gold/atlas";

export const dynamic = "force-dynamic";

export default async function Page() {
  return <DirektoriClient restaurants={await direktoriData()} />;
}
