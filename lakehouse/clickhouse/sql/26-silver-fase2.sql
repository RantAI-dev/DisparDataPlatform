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
-- Snapshot scraping OTA (Booking POC). `silver.booking_hotel_2026_09_15` sudah
-- mengetik `scraped_at` menjadi Date sehingga jam snapshot hilang; kontrak
-- `/v1/hotel-scraped` memilih snapshot terakhir per (checkin, hotel_id) dan
-- membandingkan waktunya, jadi jam harus utuh. View ini mempertahankan teks
-- Bronze apa adanya; pengetikan angka tetap dilakukan mart Gold.
CREATE OR REPLACE VIEW silver.ent_hotel_scraped AS
SELECT
    hotel_id, hotel_name, hotel_url, address, city, country,
    latitude, longitude, distance_km, star_rating,
    review_score, review_label, review_count, price_idr,
    price_currency, price_raw, rooms_left, total_room_types,
    is_available, room_types_json, checkin, checkout, adults,
    scraped_at, source
FROM lake.`bronze_file.booking_hotel_2026_09_15`;

-- Kuliner (2.1.3): gabungan restoran GCI + direktori. Generator Silver membuang
-- `id` (kunci internal), padahal id dipakai sebagai kunci dedup `nameKey`,
-- `/v1/spasial/titik/{id}`, dan tautan peta. View ini mengembalikannya apa
-- adanya; pengetikan angka dilakukan mart Gold.
CREATE OR REPLACE VIEW silver.ent_gci_venue_kurasi AS
SELECT id, name, cuisine, area, address, city, hotel, tier, rating, reviewcount,
       ratingsource, placeid, pricelevel, pricesource, needsverify
FROM lake.`bronze_file.gci_venue_kurasi`;

CREATE OR REPLACE VIEW silver.ent_gci_venue_osm AS
SELECT id, name, cuisine, area, address, city, hotel, tier, lat, lng, osmid
FROM lake.`bronze_file.gci_venue_osm`;

CREATE OR REPLACE VIEW silver.ent_gci_venue_rating AS
SELECT id, found, placeid, rating, reviewcount, source
FROM lake.`bronze_file.gci_venue_rating`;

CREATE OR REPLACE VIEW silver.ent_gci_venue_alamat AS
SELECT id, address, found
FROM lake.`bronze_file.gci_venue_alamat`;

CREATE OR REPLACE VIEW silver.ent_gci_venue_harga AS
SELECT id, pricelevel, source, found
FROM lake.`bronze_file.gci_venue_harga`;

CREATE OR REPLACE VIEW silver.ent_gci_resto_hotel AS
SELECT id, name, source
FROM lake.`bronze_file.gci_resto_hotel`;

CREATE OR REPLACE VIEW silver.ent_restoran_kurasi AS
SELECT id, name, cuisine, category, area, city, address, pricerange, pricenote,
       rating, reviewcount, ratingsource, highlights, description, sources,
       source, lat, lng
FROM lake.`bronze_file.restoran_kurasi`;

CREATE OR REPLACE VIEW silver.ent_restoran_osm AS
SELECT id, name, cuisine, category, area, city, address, lat, lng, osmid,
       phone, website
FROM lake.`bronze_file.restoran_osm`;

-- Event, MICE & seni (2.1.4). `date` tetap teks apa adanya: halaman
-- mengurutkan tanggal best-effort dari string ("2025-05-01 s/d 2025-05-03").
CREATE OR REPLACE VIEW silver.ent_event_pertunjukan AS
SELECT id, name, date, venue, organizer, type, visitors, note, category, source
FROM lake.`bronze_file.event_pertunjukan`;

CREATE OR REPLACE VIEW silver.ent_seni_venue AS
SELECT venue, wilayah, address, lat, lon, events, artists, eventcount, gold
FROM lake.`bronze_file.seni_venue`;

CREATE OR REPLACE VIEW silver.ent_artis_tampil_jakarta AS
SELECT artist, years, venue, source
FROM lake.`bronze_file.artis_tampil_jakarta`;

CREATE OR REPLACE VIEW silver.ent_artis_top_global_chart AS
SELECT artis, tahun, chart, peringkat, negara_asal, sumber
FROM lake.`bronze_sec.artis_top_global_chart`;

-- Atlas & spasial (2.1.6): lapisan titik statis yang dulu dibundel TS.
CREATE OR REPLACE VIEW silver.ent_golf AS
SELECT id, name, kind, area, city, address, lat, lng, description, established,
       highlights, holes, membership, par, sources, website, designer
FROM lake.`bronze_file.golf`;

CREATE OR REPLACE VIEW silver.ent_souvenir AS
SELECT id, name, category, product, relevance, status, address, city, district,
       lat, lng, coordsource, rating, reviews, note, url, phone
FROM lake.`bronze_file.souvenir`;
