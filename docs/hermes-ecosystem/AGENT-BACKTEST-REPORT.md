# Evaluasi agent dan token

Status: **belum tersedia benchmark reasoning/token dan backtest strategi**. Empat combo inference dan advisory native telah lulus canary konektivitas/kontrak (E09/E12), tanpa transaksi. Routing cases paket merupakan pemeriksaan metadata deterministik; marker canary bukan evaluasi reasoning model.

Canary berikut harus mencakup: intent ambigu, fakta bersumber, prompt injection, target/profile salah, retry duplicate, output tanpa bukti, cancel, provider unavailable, dan eskalasi budget. Pisahkan executor/reviewer; jangan menyebut reviewer independen tersedia hanya karena schema menolak ID yang sama.

Bandingkan baseline dan kandidat pada dataset/job acceptance setara. Catat input/output/reasoning/cached tokens dengan definisi provider, calls, latency, retry, biaya tersedia, hasil acceptance serta revision/policy. Usage belum tersedia; penghematan token belum dapat dihitung. Backtest strategi trading dan profit bukan hasil pengujian integrasi ini.
