<script setup lang="ts">
/** /gci/pariwisata/wisatawan-internasional (app/gci/pariwisata/wisatawan-internasional/page.tsx). */
const { wisatawanInternasional } = useIndikator();
const { data, error } = await useAsyncData("pariwisata-wisman", () => wisatawanInternasional());
// Data API gagal dan snapshot belum ada: halaman galat 503, bukan halaman kosong tanpa pesan.
if (error.value) throw createError({ statusCode: 503, statusMessage: "Service Unavailable", fatal: true });
</script>

<template>
  <PariwisataShell v-if="data" v-bind="data.shell" :sumber-href="data.shell.sumberHref">
    <IndikatorWismanDashboard v-bind="data.komponen.WismanDashboard" />
    <PageSection title="Data mentah & sumber" desc="Datamart wisman Jakarta — Dinas Pariwisata & Ekraf.">
      <div class="space-y-3">
        <RawDataDisclosure v-for="r in data.raw" :key="r.slug" :slug="r.slug" :title="r.title" :count="r.count" />
      </div>
    </PageSection>
  </PariwisataShell>
</template>
