# SplitSend — desain (13 Des 2026, pra-jendela)

## Aturan terverifikasi (13 Des 2026 ~22:32 WIB)
Sumber resmi tercatat di README lama: dorahacks.io/hackathon/stellar-hacks-full-orbit.
Halaman rules resmi menolak fetch teks (HTTP 405), jadi verifikasi malam ini dari
cerminan halaman resmi yang baru di-crawl (<1 menit saat dibaca):
moonhub.tools/hackathons/stellar-hacks-full-orbit-3e3e1efdf3fc dan
lumenloop.com/events/stellar-hacks-full-orbit. Keduanya sepakat:

- Submit dibuka 14 Des 2026 16:00 UTC (23:00 WIB), tenggat 29 Des 2026
  20:00 UTC (30 Des 03:00 WIB). Pra-registrasi sejak 10 Des 16:00 UTC.
- Pool 10.000 USD dibayar XLM, 10 pemenang: 3.000/2.000/1.250/1.000/750/400×5.
- Syarat: repo open-source publik (GitHub/GitLab/Bitbucket) + README jelas;
  sesuatu yang jalan di Stellar (testnet/mainnet bebas) + contract ID/tx hash;
  instruksi jalan jelas, satu perintah demo; video demo opsional.
- Penilaian /100: Working product 30, Innovation 25, Market fit 25,
  Code quality 20. **Hanya kerja selama hackathon yang dinilai.**
  Yang tak bisa dikonfirmasi juri = dianggap tidak dikerjakan.

Konsekuensi: malam ini (13 Des, sebelum jendela buka) hanya desain +
spike kelayakan lokal di `spike/` (ditandai jelas bukan kode submit).
Kode lomba dibangun mulai 14 Des 23:00 WIB di dalam jendela.

## Produk
Satu pembayaran XLM masuk langsung terbelah ke banyak penerima sesuai aturan
persen (mis. hasil garapan: 50% tabungan, 30% modal gas, 20% donasi) dalam
SATU transaksi multi-operasi Stellar klasik — atomik: semua operasi berhasil
atau semua gagal. Tanpa Soroban, tanpa modal (testnet + friendbot gratis).

Tiga lapis bukti (ini pembedanya, bukan sekadar "splitter"):
1. **Rencana belah kanonis** (JSON deterministik) di-hash SHA-256; hash 32 byte
   masuk **memo hash** transaksi. Tx on-chain terikat ke rencana persisnya.
2. **Jurnal hash-chain**: `entry = sha256(prev | plan_hash | tx_hash)`.
   Siapa pun bisa hitung ulang dari rencana terpublikasi + tx hash di Horizon
   dan mendeteksi perubahan rencana/jurnal (terbukti di spike: tamper terdeteksi).
3. **Dashboard** menampilkan aturan, simulasi, dan bukti tx (Horizon testnet).

Catatan jujur: memo tidak bisa memuat tx hash (hash baru ada sesudah tx
dikirim) — karena itu memo memuat hash rencana, jurnal mengikat tx hash
sesudahnya. Urutan ini disengaja dan didokumentasikan, bukan ditutupi.

## Keputusan teknis (dari spike terverifikasi, bukan asumsi)
- **Matematika stroop**: persen dalam basis point (5000 = 50,00%), total dalam
  stroop integer (1 XLM = 10.000.000 stroop), metode largest-remainder,
  tie-break urutan penerima (deterministik). Jumlah belahan selalu tepat sama
  dengan total — terbukti 12 tes termasuk 500 kasus acak, total 1 stroop,
  dan total janggal 10.000.001 stroop → 5.000.001/3.000.000/2.000.000.
- **Pre-flight wajib**: cek saldo ≥ total + fee sebelum bangun tx; satu operasi
  gagal menggagalkan seluruh tx (atomik), jadi validasi di depan.
- **SDK**: `stellar_sdk` TIDAK terpasang di mesin ini (dicek 13 Des:
  ModuleNotFoundError). Python stdlib tidak punya tanda tangan Ed25519, jadi
  XDR manual stdlib bukan jalan. Di dalam jendela: pasang `stellar-sdk` di
  venv + `requirements.txt` untuk juri (satu perintah demo), ATAU Node
  (v24.22.1 tersedia) + `@stellar/stellar-sdk`. Keputusan di hari pertama
  jendela berdasarkan mana yang terpasang bersih; jangan asumsikan.
- **Akun testnet**: friendbot; secret key testnet disimpan lokal, tidak masuk
  repo (`.gitignore` + hanya public key/tx hash yang dipublikasikan).

## Audit pendapat Hermes (diminta 1×, 13 Des, tidak diterima mentah)
- "Wrapper tipis di atas multi-op native; Innovation/Market fit akan minim"
  → **SAH, diterima.** Jawaban desain: lapis bukti memo-hash + jurnal +
  dashboard verifikasi adalah produknya; cerita pasar = pemula/freelancer
  Indonesia membelah penghasilan receh otomatis (tabungan/gas/donasi) tanpa
  spreadsheet manual. Tetap diakui: ini bukan inovasi protokol.
- Saran claimable balances + sponsorship ("kirim ke email/telepon, penerima
  tak perlu wallet") → **DITOLAK sebagai inti v1.** Claimant claimable balance
  adalah account ID Stellar; penerima tetap harus punya akun untuk klaim,
  jadi klaim "tanpa wallet" tidak akurat. Kompleksitas (predikat klaim,
  reserve sponsor, fee-bump) tinggi untuk solo pemula. Dicatat sebagai
  kandidat v2 bila v1 selesai jauh sebelum tenggat.
- Contoh stroop Hermes salah hitung (100 XLM disebut 100.000.000 stroop;
  yang benar 1.000.000.000) → saran largest-remainder-nya tetap benar dan
  sudah terbukti di spike; angkanya tidak dipakai.
- "Simpan rencana di IPFS" → disederhanakan: rencana JSON dipublikasikan di
  repo/dashboard; hash-nya di memo. Tanpa dependensi IPFS, verifikasi sama.

## Peta penilaian → bukti yang disiapkan
- Working product 30: tx testnet nyata multi-payment + dashboard Horizon +
  satu perintah demo dari clone bersih.
- Innovation 25: ikatan memo-hash rencana ↔ tx + jurnal hash-chain yang bisa
  diverifikasi publik (bukan splitter polos).
- Market fit 25: kasus nyata Ragil (bagi hasil garapan), bahasa sederhana,
  aturan belah bisa diganti tanpa kode (file konfigurasi).
- Code quality 20: tes unit matematika/jurnal, README jujur soal yang belum
  selesai, tidak ada secret di repo.

## Risiko
- Juri tak bisa menjalankan demo = dianggap tidak dikerjakan → uji clone
  bersih sebelum submit; instruksi satu perintah.
- Friendbot/Horizon testnet down saat demo → simpan tx hash + tangkapan
  bukti di repo; dashboard bisa menampilkan bukti tersimpan.
- Kerja pra-jendela tidak dinilai → spike ditandai jelas; kode lomba ditulis
  di dalam jendela, riwayat commit menunjukkan itu.
