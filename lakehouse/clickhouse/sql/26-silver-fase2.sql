-- Fase 2 Medallion — Core Silver untuk domain P1.
--
-- Hanya objek BARU (`silver.ent_*`); view Silver lama tidak ditimpa karena masih
-- dibaca halaman/pipeline yang belum pindah. Semua perintah idempoten
-- (`CREATE OR REPLACE VIEW`), tanpa operasi destruktif.

-- Generator Silver otomatis membuang kolom `id` (dipakai sebagai kunci internal),
-- padahal kontrak REST `/v1/gmti/*` memakai id asli SIMAS untuk `GmtiPlace.id`
-- ("simas-<id>") dan `/v1/spasial/titik/{id}`. View ini mengembalikannya tanpa
-- mengubah `silver.gmti_ibadah` yang sudah ada.
CREATE OR REPLACE VIEW silver.ent_gmti_ibadah AS
SELECT
    toString(id)  AS id,
    name,
    jenis,
    tipologi,
    address,
    kota,
    kecamatan,
    lat,
    lon
FROM lake.`bronze_file.gmti_ibadah`;

-- Sama untuk tempat halal: `id` (`simas-19`, `halal-…`) dipakai apa adanya
-- sebagai kunci `/v1/spasial/titik/{id}` dan `GmtiPlace.id`.
CREATE OR REPLACE VIEW silver.ent_gmti_tempat AS
SELECT
    toString(id) AS id,
    name,
    pillar,
    kind,
    dataset,
    href,
    address,
    city,
    district,
    lat,
    lon,
    cert,
    note
FROM lake.`bronze_file.gmti_tempat`;
