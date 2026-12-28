# SplitSend — checklist submit (tenggat 29 Des 2026 20:00 UTC / 30 Des 03:00 WIB)

Pemilik: [M] = Muse, [R] = Ragil (akun/nama pribadi), [M+R] = Muse siapkan, Ragil setujui.

## Jendela hackathon 14 Des 23:00 WIB – 30 Des 03:00 WIB
- [x] [M] 14 Des malam: putuskan SDK (stellar-sdk Python venv vs Node) dari
      hasil pasang bersih nyata; catat di README.
- [x] [M] Akun testnet via friendbot (pengirim + penerima); secret hanya lokal.
- [x] [M] Kode lomba di dalam jendela: bangun tx multi-payment + memo hash
      rencana, kirim ke testnet, simpan tx hash bukti.
- [x] [M] Verifikasi independen: baca tx dari Horizon, cocokkan operasi
      payment + memo hash dengan rencana; jurnal hash-chain terverifikasi.
- [x] [M] Dashboard membaca Horizon testnet (bukti asli, bukan placeholder).
- [x] [M] Tes unit + uji clone bersih satu perintah demo.
- [x] [M] README final: apa, untuk siapa, cara jalan, tx hash, yang belum selesai.
- [ ] [M+R] Repo publik GitHub/GitLab atas nama Ragil — Muse siapkan isi,
      Ragil setujui sebelum publik (posting nama pribadi butuh katanya).
- [ ] [R] Registrasi + submit DoraHacks atas akun Ragil sendiri, sebelum
      29 Des 20:00 UTC. Target internal: submit ≤28 Des (buffer 1 hari).
- [ ] [M+R] Video demo opsional ≤3 menit bila waktu cukup (bukan syarat).

## Sudah selesai pra-jendela (13 Des 2026, tidak diklaim sebagai kerja lomba)
- [x] Verifikasi aturan/tenggat/penilaian dari cerminan halaman resmi
      (rules resmi 405 saat fetch teks — cek lagi di browser bila perlu).
- [x] DESIGN.md + audit pendapat Hermes.
- [x] Spike lokal: matematika stroop largest-remainder, hash rencana,
      jurnal hash-chain, 12/12 tes lolos, dashboard demo lokal.

## Dilarang
- Dana asli/mainnet, secret key masuk repo, janji menang, mengklaim spike
  pra-jendela sebagai kode lomba.

## Bukti malam pertama jendela (14 Des 2026 ~23:05-23:20 WIB)
- SDK: Python stellar-sdk 17.0.2, pasang bersih venv terverifikasi.
- Tx testnet: 882a5b3365ccfc831ff251fe3e0793c7c5b026e4119ca5f646ec0aa5ee62c6e6
  (ledger 6248453, fee 300 stroop, 3 payment 5.0000001/3.0000000/2.0000000 XLM,
  memo hash = plan hash 169f9204...d89). Verifikasi Horizon independen OK,
  delta saldo penerima tepat stroop, jurnal 1 entri terverifikasi.
- Tes unit 17/17. Clone bersih satu perintah ./run_demo.sh lolos di /tmp
  (tx kedua 0994078ef3a9426241ebbfd859230dae22629f01e0d22177539051ee4e811c37,
  jurnal berantai jadi 2 entri, VERIFY OK). Git lokal commit 11757fa, belum publik.
- Sisa: repo publik [M+R] + submit DoraHacks [R] sebelum 29 Des 20:00 UTC
  (target internal ≤28 Des), video opsional.
