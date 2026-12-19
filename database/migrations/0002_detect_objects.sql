-- Fase 5: kategori objek yang dideteksi per kamera (dipisah koma).
-- Nilai: person, vehicle, animal. Default orang + kendaraan; kamera lama ikut default.
ALTER TABLE cameras ADD COLUMN detect_objects TEXT NOT NULL DEFAULT 'person,vehicle';
