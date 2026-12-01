"use strict";
/*
 * Jakarta Trip Planner - logika halaman
 *
 *   1. Muat /api/data (kandidat, tag, moda, nilai bawaan), isi form dan galeri tempat.
 *   2. Dua tampilan dalam satu halaman: #rencana (form + inspirasi + cara pakai) dan #jadwal (hasil).
 *   3. Kumpulkan form menjadi kamus masukan (bentuknya sama dengan ga/masukan.py), kirim ke /api/rencana.
 *   4. Gambar hasil: ringkasan, tabel per hari, peta rute hari terpilih, versi cetak, dan detail GA.
 *   5. Simpan sebagian: tempat yang dikunci dikirim sebagai "kunci", lalu GA mencari ulang sisanya.
 *
 * Teks dari data selalu dimasukkan lewat textContent, tidak lewat innerHTML.
 */

// ===================================================================================== konstanta

const PER_HALAMAN = 8;
const TITIK_POPULER = [["ID007", "Monas"], ["ID133", "Kota Tua"], ["ID040", "Ancol"]];
const FAVORIT = ["ID007", "ID133", "ID028", "ID040", "ID119", "ID102", "ID177", "ID127"]; // urutan awal galeri
const HARI_URUT = [1, 2, 3, 4, 5, 6, 0]; // Senin dulu
const NAMA_HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];

const state = {
  data: null,
  byId: new Map(),
  labelTag: {},
  titikAwal: null,
  wajib: [],
  hindari: [],
  minat: {},
  moda: "taksi",
  rencana: null,
  memuat: false,
  kunci: [], // [{id, hari}] urut menurut hari lalu urutan kunjungan
  tab: 1,
  galeri: { tag: "", q: "", tampil: PER_HALAMAN },
};

const peta = { rute: null, lapis: null, penanda: new Map(), awal: null, awalLapis: null };

// ===================================================================================== utilitas

const $ = (sel) => document.querySelector(sel);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

function svg(tag, attrs = {}) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

const pad = (n) => String(n).padStart(2, "0");
const jam = (m) => `${pad(Math.floor(m / 60) % 24)}:${pad(m % 60)}`;
const ribuan = (x) => Math.round(x).toLocaleString("id-ID");
const rp = (x) => `Rp ${ribuan(x)}`;
const km = (m) => (m / 1000).toLocaleString("id-ID", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " km";
const angka = (x, d = 2) => Number(x).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const labelTag = (t) => state.labelTag[t] || t;
const kategori = (tags) => tags.map((t, i) => (i ? labelTag(t).toLowerCase() : labelTag(t))).join(", ");

/* 90 -> "90 menit", 120 -> "2 jam", 150 -> "2 jam 30 menit" */
function lama(menit) {
  if (menit % 60 === 0 && menit >= 60) return `${menit / 60} jam`;
  if (menit < 120) return `${menit} menit`;
  return `${Math.floor(menit / 60)} jam ${menit % 60} menit`;
}

function rentang(r) {
  if (!r) return "tutup";
  return r[0] === 0 && r[1] === 1440 ? "24 jam" : `${jam(r[0])}–${r[1] === 1440 ? "24:00" : jam(r[1])}`;
}

/* Jam buka seminggu, hari berurutan dengan jam sama digabung: "Selasa–Minggu 09:00–15:00, Senin tutup". */
function jamMingguan(jamHari) {
  if (!jamHari) return "Tidak tercatat";
  const bagian = [];
  for (const h of HARI_URUT) {
    const teks = rentang(jamHari[h]);
    const akhir = bagian.at(-1);
    if (akhir && akhir.teks === teks) akhir.sampai = h;
    else bagian.push({ dari: h, sampai: h, teks });
  }
  if (bagian.length === 1) return bagian[0].teks === "24 jam" ? "Buka 24 jam setiap hari" : `Setiap hari ${bagian[0].teks}`;
  return bagian.map((b) => `${NAMA_HARI[b.dari]}${b.sampai !== b.dari ? "–" + NAMA_HARI[b.sampai] : ""} ${b.teks}`).join(", ");
}

/* Foto tempat. Jika gagal dimuat, diganti gambar datar supaya tata letak tetap rapi. */
function foto(d, kelas = "") {
  const wadah = el("div", { class: `ph ${kelas}` });
  const cadangan = () => { wadah.classList.add("empty"); wadah.replaceChildren(); };
  if (!d.foto) {
    cadangan();
    return wadah;
  }
  wadah.append(el("img", {
    src: d.foto, alt: "", loading: "lazy", referrerpolicy: "no-referrer", decoding: "async",
    onerror: cadangan,
    onload: (e) => { if (e.target.naturalWidth <= 120) cadangan(); }, // gambar pengganti dari situs (foto dihapus)
  }));
  return wadah;
}

// ===================================================================================== tampilan

function arahkan() {
  const tujuan = location.hash.slice(1) || "rencana";
  const lihat = tujuan === "jadwal" ? "jadwal" : "rencana";
  document.body.dataset.view = lihat;
  $("#view-rencana").hidden = lihat !== "rencana";
  $("#view-jadwal").hidden = lihat !== "jadwal";
  for (const a of document.querySelectorAll("[data-nav]")) {
    a.toggleAttribute("aria-current", a.dataset.nav === tujuan);
    if (a.dataset.nav === tujuan) a.setAttribute("aria-current", "page");
  }
  if (lihat === "jadwal") {
    $("#memuat").hidden = !state.memuat;
    $("#kosong").hidden = state.memuat || Boolean(state.rencana);
    $("#rencana").hidden = state.memuat || !state.rencana;
    $("#ringkasan").hidden = state.memuat || !state.rencana;
    if (peta.rute && state.rencana) setTimeout(() => { peta.rute.invalidateSize(); gambarRute(); }, 0);
  }
  const sasaran = tujuan === "daftar-tempat" || tujuan === "cara-pakai" ? document.getElementById(tujuan) : null;
  if (sasaran) sasaran.scrollIntoView({ behavior: "smooth" });
  else window.scrollTo({ top: 0 });
}

// ===================================================================================== form

function isiForm() {
  const d = state.data;
  const b = d.bawaan;

  for (let i = 1; i <= 7; i++) $("#hari").append(el("option", { value: i, text: `${i} hari` }));
  d.hari.forEach((h) => $("#hari-mulai").append(el("option", { value: h, text: h[0].toUpperCase() + h.slice(1) })));
  $("#hari").value = b.hari;
  $("#hari-mulai").value = b.hari_mulai;
  $("#jam-mulai").value = b.jam[0];
  $("#jam-selesai").value = b.jam[1];
  $("#dewasa").value = b.dewasa;
  $("#anak").value = b.anak;
  $("#anggaran").value = ribuan(b.anggaran);

  for (const m of d.moda) {
    const info = m.parkir ? `Bensin, parkir ${rp(m.parkir)} per tempat, ${m.kapasitas} orang per kendaraan`
      : `Tarif per km, ${m.kapasitas} orang per mobil`;
    $("#moda").append(el("button", {
      type: "button", class: "mode", role: "radio", "data-moda": m.kode, "aria-checked": "false", title: info,
      onclick: () => pilihModa(m.kode),
    }, el("strong", { text: m.nama.split(" ")[0] }), el("small", { text: `Rp${ribuan(m.per_km)} per km` })));
  }
  pilihModa(b.moda);

  for (const t of d.tag) {
    const nilai = el("output", { text: "0" });
    const geser = el("input", {
      type: "range", min: "0", max: "1", step: "0.1", value: "0", "aria-label": `Minat ${t.label}`,
      oninput: (e) => aturMinat(t.kode, Number(e.target.value), nilai, e.target),
    });
    $("#minat").append(el("div", { class: "interest" }, el("span", { class: "name", text: t.label }), geser, nilai));
  }

  buatPicker($('[data-picker="titik_awal"]'), (x) => aturTitikAwal(x.id), true);
  $("#buka-peta-awal").before(...TITIK_POPULER.filter(([id]) => state.byId.has(id)).map(([id, nama]) =>
    el("button", { type: "button", "data-id": id, text: nama, onclick: () => aturTitikAwal(id) })));
  buatPicker($('[data-picker="wajib"]'), (x) => tambahDaftar("wajib", x.id));
  buatPicker($('[data-picker="hindari"]'), (x) => tambahDaftar("hindari", x.id));
  aturTitikAwal(b.titik_awal);

  $("#buka-peta-awal").addEventListener("click", bukaPetaAwal);
  $("#buka-lanjut").addEventListener("click", (e) => {
    const buka = $("#lanjut").hidden;
    $("#lanjut").hidden = !buka;
    e.target.setAttribute("aria-expanded", String(buka));
  });
  $("#jam-beda").addEventListener("change", aturJamPerHari);
  $("#hari").addEventListener("change", aturJamPerHari);
  $("#anggaran").addEventListener("input", (e) => {
    const digit = e.target.value.replace(/\D/g, "");
    e.target.value = digit ? ribuan(Number(digit)) : "";
  });
  $("#form").addEventListener("submit", (e) => { e.preventDefault(); kirim(); });
  $("#buat-ulang").addEventListener("click", () => kirim(true));
  $("#simpan-jadwal").addEventListener("click", () => window.print());
  $("#lepas-kunci").addEventListener("click", () => { state.kunci = []; perbaruiKunci(); });
}

function pilihModa(kode) {
  state.moda = kode;
  for (const b of document.querySelectorAll(".mode")) b.setAttribute("aria-checked", String(b.dataset.moda === kode));
}

function aturMinat(tag, nilai, keluaran, geser) {
  if (nilai > 0) state.minat[tag] = nilai;
  else delete state.minat[tag];
  keluaran.textContent = nilai % 1 ? angka(nilai, 1) : String(nilai);
  geser.style.setProperty("--isi", `${nilai * 100}%`);
}

function aturTitikAwal(id) {
  const d = state.byId.get(id);
  state.titikAwal = d ? d.id : null;
  $("#titik-awal").value = d ? d.nama : "";
  $("#titik-awal").classList.remove("invalid");
  for (const b of document.querySelectorAll("#pilihan-cepat button[data-id]")) {
    b.setAttribute("aria-pressed", String(b.dataset.id === state.titikAwal));
  }
  if (peta.awal) tandaiAwal();
  gambarGaleri();
}

function aturJamPerHari() {
  const beda = $("#jam-beda").checked;
  const wadah = $("#jam-per-hari");
  wadah.hidden = !beda;
  for (const x of ["#jam-mulai", "#jam-selesai"]) $(x).disabled = beda;
  if (!beda) return;
  const n = Number($("#hari").value) || 1;
  const sebelumnya = [...wadah.querySelectorAll(".day-row")].map((r) => [r.querySelector(".mulai").value, r.querySelector(".selesai").value]);
  wadah.replaceChildren(...Array.from({ length: n }, (_, i) => {
    const [a, b] = sebelumnya[i] || [$("#jam-mulai").value, $("#jam-selesai").value];
    return el("div", { class: "day-row" },
      el("span", { text: `Hari ${i + 1}` }),
      el("input", { type: "time", class: "field mulai", value: a, "aria-label": `Jam mulai hari ${i + 1}` }),
      el("input", { type: "time", class: "field selesai", value: b, "aria-label": `Jam selesai hari ${i + 1}` }));
  }));
}

function tambahDaftar(nama, id) {
  const lawan = nama === "wajib" ? "hindari" : "wajib";
  state[lawan] = state[lawan].filter((x) => x !== id); // satu tempat tidak boleh ada di dua daftar
  if (state[nama].includes(id)) state[nama] = state[nama].filter((x) => x !== id);
  else state[nama].push(id);
  tampilkanDaftar();
}

function tampilkanDaftar() {
  for (const nama of ["wajib", "hindari"]) {
    $(`#chips-${nama}`).replaceChildren(...state[nama].map((id) => {
      const d = state.byId.get(id);
      return el("li", {}, d.nama, el("button", {
        type: "button", "aria-label": `Hapus ${d.nama}`, text: "×",
        onclick: () => { state[nama] = state[nama].filter((x) => x !== id); tampilkanDaftar(); },
      }));
    }));
  }
  gambarGaleri();
}

/* Kolom cari tempat dengan daftar pilihan bergambar. tunggal = true untuk tempat berangkat. */
function buatPicker(root, onPick, tunggal = false) {
  const input = root.querySelector("input");
  const list = root.querySelector(".options");
  let hasil = [];
  let aktif = -1;

  const tutup = () => { list.hidden = true; aktif = -1; };

  function cari() {
    const q = input.value.trim().toLowerCase();
    const cocok = (d) => d.nama.toLowerCase().includes(q) || d.nama_asli.toLowerCase().includes(q);
    const awalan = (d) => (d.nama.toLowerCase().startsWith(q) ? 0 : 1);
    hasil = state.data.destinasi
      .filter((d) => !q || cocok(d))
      .sort((a, b) => awalan(a) - awalan(b) || a.nama.localeCompare(b.nama))
      .slice(0, 8);
    aktif = hasil.length ? 0 : -1;
    gambar();
    list.hidden = false;
  }

  function gambar() {
    if (!hasil.length) {
      list.replaceChildren(el("li", { class: "none", text: "Tempat dengan nama itu belum ada di daftar" }));
      return;
    }
    list.replaceChildren(...hasil.map((d, i) => el("li", {
      class: i === aktif ? "active" : null,
      onmousedown: (e) => { e.preventDefault(); pilih(i); },
    }, foto(d), el("div", {}, el("strong", { text: d.nama }),
      el("small", { text: `${kategori(d.tags)} · ${d.tiket ? rp(d.tiket) : "gratis"}` })))));
  }

  function pilih(i) {
    if (!hasil[i]) return;
    onPick(hasil[i]);
    if (!tunggal) input.value = "";
    tutup();
  }

  input.addEventListener("input", () => { if (tunggal) state.titikAwal = null; cari(); });
  input.addEventListener("focus", () => { if (!tunggal || !state.titikAwal) cari(); });
  input.addEventListener("blur", () => {
    tutup();
    if (tunggal && !state.titikAwal) input.classList.add("invalid");
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" && list.hidden) return cari();
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && hasil.length) {
      e.preventDefault();
      aktif = (aktif + (e.key === "ArrowDown" ? 1 : -1) + hasil.length) % hasil.length;
      gambar();
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (!list.hidden) pilih(aktif);
    } else if (e.key === "Escape") {
      tutup();
    }
  });
}

/* "Pilih di peta": peta kecil berisi semua tempat; klik titik lalu "Berangkat dari sini". */
function bukaPetaAwal(e) {
  const wadah = $("#peta-awal-wadah");
  wadah.hidden = !wadah.hidden;
  e.target.setAttribute("aria-expanded", String(!wadah.hidden));
  if (wadah.hidden) return;
  if (typeof L === "undefined") {
    wadah.replaceChildren(el("p", { class: "hint", text: "Peta belum bisa dimuat. Ketik nama tempatnya di kolom di atas." }));
    return;
  }
  if (!peta.awal) {
    peta.awal = L.map("peta-awal", { scrollWheelZoom: false }).setView([-6.215, 106.845], 11);
    ubin(peta.awal);
    for (const d of state.data.destinasi) {
      L.marker([d.lat, d.lng], { icon: L.divIcon({ className: "", html: '<div class="mk dot"></div>', iconSize: [12, 12] }) })
        .bindTooltip(d.nama, { direction: "top", offset: [0, -6] })
        .bindPopup(() => el("div", { class: "pop" }, foto(d), el("h4", { text: d.nama }),
          el("p", { text: kategori(d.tags) }),
          el("button", { type: "button", text: "Berangkat dari sini", onclick: () => { aturTitikAwal(d.id); peta.awal.closePopup(); } })),
        { maxWidth: 240, minWidth: 230 })
        .addTo(peta.awal);
    }
    peta.awalLapis = L.layerGroup().addTo(peta.awal);
  }
  setTimeout(() => { peta.awal.invalidateSize(); tandaiAwal(); }, 0);
}

function tandaiAwal() {
  peta.awalLapis.clearLayers();
  const d = state.byId.get(state.titikAwal);
  if (!d) return;
  L.marker([d.lat, d.lng], { icon: ikonAwal(d), zIndexOffset: 1000 }).bindTooltip(`Berangkat dari ${d.nama}`).addTo(peta.awalLapis);
}

function masukan() {
  const jamHari = $("#jam-beda").checked
    ? [...document.querySelectorAll("#jam-per-hari .day-row")].map((r) => [r.querySelector(".mulai").value, r.querySelector(".selesai").value])
    : [$("#jam-mulai").value, $("#jam-selesai").value];
  const opsional = (sel) => ($(sel).value === "" ? null : Number($(sel).value));
  return {
    titik_awal: state.titikAwal,
    kunjungi_titik_awal: $("#kunjungi-awal").checked,
    anggaran: Number($("#anggaran").value.replace(/\D/g, "")),
    hari: Number($("#hari").value),
    hari_mulai: $("#hari-mulai").value,
    jam: jamHari,
    dewasa: Number($("#dewasa").value),
    anak: Number($("#anak").value || 0),
    moda: state.moda,
    minat: state.minat,
    wajib: state.wajib,
    hindari: state.hindari,
    min_per_hari: opsional("#min-hari"),
    maks_per_hari: opsional("#maks-hari"),
    kunci: state.kunci.map((k) => [k.id, k.hari]),
  };
}

/* Cek isian sederhana di peramban supaya kesalahan ketik langsung terlihat di dekat kolomnya. */
function cekIsian() {
  for (const f of document.querySelectorAll("#form .invalid")) f.classList.remove("invalid");
  const salah = [];
  const tandai = (sel, pesan) => { $(sel).classList.add("invalid"); salah.push(pesan); };
  if (!state.titikAwal) tandai("#titik-awal", "Pilih tempat berangkat dari daftar.");
  const pasangan = $("#jam-beda").checked
    ? [...document.querySelectorAll("#jam-per-hari .day-row")].map((r) => [r.querySelector(".mulai"), r.querySelector(".selesai")])
    : [[$("#jam-mulai"), $("#jam-selesai")]];
  for (const [a, b] of pasangan) {
    if (!a.value || !b.value || b.value <= a.value) {
      b.classList.add("invalid");
      salah.push("Jam selesai harus lebih lambat dari jam mulai.");
      break;
    }
  }
  if (!(Number($("#dewasa").value) >= 1)) tandai("#dewasa", "Minimal ada 1 orang dewasa.");
  if (!(Number($("#anak").value || 0) >= 0)) tandai("#anak", "Jumlah anak tidak boleh kurang dari 0.");
  if (!(Number($("#anggaran").value.replace(/\D/g, "")) > 0)) tandai("#anggaran", "Isi anggaran totalnya dulu.");
  const mn = $("#min-hari").value;
  const mx = $("#maks-hari").value;
  if (mn !== "" && mx !== "" && Number(mn) > Number(mx)) {
    $("#lanjut").hidden = false;
    tandai("#min-hari", "Jumlah tempat paling sedikit tidak boleh lebih dari paling banyak.");
  }
  if (salah.length) {
    tampilkanGalat({ jenis: "isian", daftar: salah });
    const pertama = document.querySelector("#form .invalid");
    if (pertama) {
      pertama.scrollIntoView({ behavior: "smooth", block: "center" });
      pertama.focus({ preventScroll: true });
    }
  } else {
    $("#galat").hidden = true;
  }
  return !salah.length;
}

// ===================================================================================== galeri tempat

function siapkanGaleri() {
  const filter = $("#filter-tag");
  const tombol = (kode, label) => el("button", {
    type: "button", "data-tag": kode, "aria-pressed": String(kode === ""), text: label,
    onclick: () => {
      state.galeri.tag = kode;
      state.galeri.tampil = PER_HALAMAN;
      for (const b of filter.children) b.setAttribute("aria-pressed", String(b.dataset.tag === kode));
      gambarGaleri();
    },
  });
  filter.append(tombol("", "Semua"), ...state.data.tag.map((t) => tombol(t.kode, t.label)));
  $("#cari-galeri").addEventListener("input", (e) => {
    state.galeri.q = e.target.value.trim().toLowerCase();
    state.galeri.tampil = PER_HALAMAN;
    gambarGaleri();
  });
  $("#lebih-banyak").addEventListener("click", () => { state.galeri.tampil = Infinity; gambarGaleri(); });
}

function gambarGaleri() {
  if (!state.data) return;
  const { tag, q, tampil } = state.galeri;
  const urut = (d) => (FAVORIT.includes(d.id) ? FAVORIT.indexOf(d.id) : FAVORIT.length);
  const daftar = state.data.destinasi
    .filter((d) => (!tag || d.tags.includes(tag)) && (!q || d.nama.toLowerCase().includes(q) || d.nama_asli.toLowerCase().includes(q)))
    .sort((a, b) => urut(a) - urut(b) || a.nama.localeCompare(b.nama));
  const kartu = daftar.slice(0, tampil).map((d) => {
    const tanda = state.titikAwal === d.id ? "Tempat berangkat"
      : state.wajib.includes(d.id) ? "Harus dikunjungi" : state.hindari.includes(d.id) ? "Dilewati" : null;
    return el("button", { type: "button", class: "paper card", onclick: () => bukaDetail(d) },
      foto(d),
      el("h3", { text: d.nama }),
      el("p", { class: "cat", text: kategori(d.tags) }),
      el("p", { class: "dur", text: `Sekitar ${lama(d.durasi)}` }),
      tanda ? el("span", { class: "mark", text: tanda }) : null);
  });
  $("#galeri").replaceChildren(...(kartu.length ? kartu : [el("p", { class: "cards-empty", text: "Belum ada tempat yang cocok dengan pencarianmu." })]));
  $("#lebih-banyak").hidden = daftar.length <= tampil;
  $("#lebih-banyak").textContent = `Lihat semua ${daftar.length} tempat`;
}

function sumberJam(d) {
  if (d.jam_dasar === "gmaps") return "Google Maps, Desember 2026";
  if (d.jam_dasar === "dataset") return "Google Places (data asli, 2020)";
  try { return new URL(d.jam_sumber.split(" ")[0]).hostname.replace(/^www\./, ""); } catch { return "situs resmi atau berita"; }
}

function bukaDetail(d) {
  const dialog = $("#detail-tempat");
  const aksi = [
    ["Berangkat dari sini", state.titikAwal === d.id, () => aturTitikAwal(d.id)],
    ["Harus dikunjungi", state.wajib.includes(d.id), () => tambahDaftar("wajib", d.id)],
    ["Lewati", state.hindari.includes(d.id), () => tambahDaftar("hindari", d.id)],
  ];
  dialog.replaceChildren(
    el("button", { type: "button", class: "close", "aria-label": "Tutup", text: "×", onclick: () => dialog.close() }),
    foto(d),
    el("h2", { id: "detail-nama", text: d.nama }),
    el("p", { class: "cat", text: kategori(d.tags) }),
    el("dl", {},
      el("dt", { text: "Tiket masuk" }), el("dd", { text: d.tiket ? `${rp(d.tiket)} per orang` : "Gratis" }),
      el("dt", { text: "Lama di sana" }), el("dd", { text: `Sekitar ${lama(d.durasi)}` }),
      el("dt", { text: "Jam buka" }), el("dd", { text: jamMingguan(d.jam) }),
      el("dt", { text: "Sumber jam" }), el("dd", { text: sumberJam(d) })),
    d.foto_kredit ? el("p", { class: "credit", text: `Foto: ${d.foto_kredit}` }) : null,
    el("div", { class: "acts" }, aksi.map(([label, aktif, fn]) => el("button", {
      type: "button", class: "btn btn-soft", "aria-pressed": String(aktif), text: label,
      onclick: () => { fn(); dialog.close(); },
    }))));
  dialog.showModal();
}

// ===================================================================================== kirim

async function kirim(ulang = false) {
  if (!cekIsian()) return;
  const tombol = $("#tombol");
  for (const b of [tombol, $("#buat-ulang")]) b.disabled = true;
  tombol.textContent = "Sedang menyusun…";
  state.memuat = true;
  if (location.hash === "#jadwal") arahkan();
  else location.hash = "#jadwal";
  try {
    const res = await fetch("/api/rencana", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // "Buat jadwal lain" memakai benih acak supaya algoritma genetika memberi susunan lain
      body: JSON.stringify(ulang ? { ...masukan(), ga: { seed: Math.floor(Math.random() * 1e6) } } : masukan()),
    });
    const hasil = await res.json();
    state.memuat = false;
    if (hasil.ok) {
      $("#galat").hidden = true;
      tampilkanRencana(hasil.rencana);
      arahkan();
    } else {
      gagal(hasil);
    }
  } catch (err) {
    state.memuat = false;
    gagal({ jenis: "server", alasan: "server sedang tidak bisa dihubungi, coba beberapa saat lagi" });
  } finally {
    for (const b of [tombol, $("#buat-ulang")]) b.disabled = false;
    tombol.textContent = "Buat jadwal";
  }
}

function gagal(g) {
  state.rencana = null; // rencana lama tidak ditampilkan sebagai hasil isian baru
  state.kunci = [];
  tampilkanGalat(g);
  location.hash = "#rencana";
  setTimeout(() => $("#galat").scrollIntoView({ behavior: "smooth", block: "center" }), 50);
}

function tampilkanGalat(g) {
  const kapital = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);
  let isi;
  if (g.jenis === "isian") {
    isi = [el("h3", { text: "Ada isian yang perlu dicek" }), el("ul", {}, g.daftar.map((p) => el("li", { text: p })))];
  } else {
    const alasan = String(g.alasan || "").replace(/^Masukan tidak valid: /, "").split("; ");
    isi = [
      el("h3", { text: g.jenis === "pracek" ? "Jadwal belum bisa dibuat" : "Ada isian yang perlu diperbaiki" }),
      alasan.length > 1 ? el("ul", {}, alasan.map((a) => el("li", { text: kapital(a) + "." })))
        : el("p", { text: kapital(alasan[0]) + "." }),
      g.saran ? el("p", {}, el("b", { text: "Coba: " }), kapital(g.saran) + ".") : null,
    ];
  }
  $("#galat").replaceChildren(...isi);
  $("#galat").hidden = false;
}

// ===================================================================================== hasil

function tampilkanRencana(r) {
  state.rencana = r;
  state.kunci = [];
  r.hari.forEach((h) => h.kunjungan.forEach((v) => { if (v.terkunci) state.kunci.push({ id: v.id, hari: h.ke }); }));
  const s = r.ringkasan;
  const stat = (judul, nilai) => el("div", {}, el("dt", { text: judul }), el("dd", { text: nilai }));
  $("#ringkasan").replaceChildren(
    stat("Jumlah tempat", `${s.tempat} tempat`),
    stat("Lama perjalanan", `${r.masukan.hari} hari`),
    stat("Jarak total", km(s.jarak_m)),
    stat("Biaya", rp(s.biaya)),
    stat("Sisa anggaran", rp(s.sisa)),
  );
  state.tab = (r.hari.find((h) => h.kunjungan.length) || r.hari[0]).ke;
  $("#tab-hari").replaceChildren(...r.hari.map((h) => el("button", {
    type: "button", role: "tab", "aria-selected": "false", onclick: () => pilihTab(h.ke),
    text: `Hari ${h.ke} (${h.nama_hari})`,
  })));
  $("#kotak-peringatan").hidden = !r.peringatan.length;
  $("#peringatan").replaceChildren(...r.peringatan.map((w) => el("li", { text: w })));
  siapkanPeta();
  pilihTab(state.tab);
  perbaruiKunci();
  gambarCetak();
  gambarGA(r);
}

function pilihTab(ke) {
  state.tab = ke;
  [...$("#tab-hari").children].forEach((b, i) => b.setAttribute("aria-selected", String(i + 1 === ke)));
  $("#judul-rute").textContent = `Rute hari ${ke}`;
  gambarJadwal();
  gambarRute();
}

const modaPendek = () => state.rencana.masukan.moda.split(" ")[0];

function selRuas(x) {
  if (!x) return el("td", { class: "jalan muted", text: "-" });
  if (x.jarak_m === 0 && x.tempuh === 0) return el("td", { class: "jalan", "data-k": "Perjalanan" }, el("b", { text: "Lokasi sama" }));
  return el("td", { class: "jalan", "data-k": "Perjalanan" },
    el("b", { text: `${modaPendek()} ${x.tempuh} menit` }),
    el("small", { text: `${km(x.jarak_m)}, ${x.biaya ? rp(x.biaya) : "tanpa biaya"}` }));
}

function tabelHari(h, cetak = false) {
  const awal = state.rencana.masukan.titik_awal.nama;
  if (!h.kunjungan.length) {
    return el("p", { class: "day-empty", text: h.dilewati ? "Tidak ada tempat yang muat pada jam hari ini, jadi hari ini dilewati."
      : "Tidak ada kunjungan pada hari ini." });
  }
  const dasar = (waktu, teks, ruas) => el("tr", { class: "base" },
    el("td", { class: "t", text: waktu }), el("td", { class: "tempat", text: teks }),
    el("td", { class: "lama muted", text: "-" }), el("td", { class: "tiket muted", text: "-" }), selRuas(ruas));
  const baris = [dasar(jam(h.mulai), `Berangkat dari ${awal}`, null)];
  for (const v of h.kunjungan) baris.push(barisTempat(h, v, cetak));
  baris.push(dasar(jam(h.pulang.jam), `Kembali ke ${awal}`, h.pulang));
  const tiket = h.kunjungan.reduce((n, v) => n + v.tiket, 0);
  const parkir = h.kunjungan.reduce((n, v) => n + v.parkir, 0);
  const jalan = h.kunjungan.reduce((n, v) => n + v.ruas.biaya, 0) + h.pulang.biaya + parkir;
  baris.push(el("tr", { class: "total" },
    el("td", {}), el("td", { text: `Total hari ${h.ke}` }), el("td", {}),
    el("td", { class: "tiket", "data-k": "Tiket", text: tiket ? rp(tiket) : "Gratis" }),
    el("td", { class: "jalan", "data-k": "Perjalanan" }, rp(jalan),
      parkir ? el("small", { text: ` termasuk parkir ${rp(parkir)}` }) : null)));
  return el("table", { class: "tbl" },
    el("thead", {}, el("tr", {}, ["Waktu", "Tempat", "Lama", "Tiket", "Perjalanan ke sini"].map((t) => el("th", { text: t })))),
    el("tbody", {}, baris));
}

function barisTempat(h, v, cetak) {
  const dikunci = state.kunci.some((k) => k.id === v.id);
  const info = [`Buka ${rentang(v.jam_buka)}`, `skor minat ${angka(v.minat, 1)}`];
  const tempat = el("div", { class: "place" },
    foto(v),
    el("div", {},
      el("h4", {}, v.nama,
        v.wajib && !v.terkunci ? el("span", { class: "badge", text: "Wajib" }) : null,
        dikunci ? el("span", { class: "badge", text: "Dikunci" }) : null),
      el("p", { class: "info", text: info.join(" · ") }),
      v.tunggu ? el("p", { class: "flag", text: `Tiba ${jam(v.tiba)}, menunggu buka ${v.tunggu} menit` }) : null,
      el("p", { class: "why", text: `${v.alasan}.` }),
      cetak ? null : el("div", { class: "row-act" },
        el("button", { type: "button", class: "link", text: "Lihat di peta", onclick: () => fokusPeta(v.id) }),
        el("button", {
          type: "button", class: "link", "aria-pressed": String(dikunci),
          title: "Tempat yang dikunci tetap di hari ini saat kamu buat jadwal lain",
          text: dikunci ? "Dikunci" : "Kunci tempat ini", onclick: () => toggleKunci(h.ke, v.id),
        }))));
  return el("tr", { id: cetak ? null : `tempat-${v.id}` },
    el("td", { class: "t", text: jam(v.mulai) }),
    el("td", { class: "tempat" }, tempat),
    el("td", { class: "lama", "data-k": "Lama", text: lama(v.selesai - v.mulai) }),
    el("td", { class: "tiket", "data-k": "Tiket" }, v.tiket ? rp(v.tiket) : "Gratis",
      v.parkir ? el("small", { class: "muted", text: ` + parkir ${rp(v.parkir)}` }) : null),
    selRuas(v.ruas));
}

function gambarJadwal() {
  const h = state.rencana.hari.find((x) => x.ke === state.tab);
  $("#jadwal").replaceChildren(tabelHari(h));
}

function gambarCetak() {
  const r = state.rencana;
  const m = r.masukan;
  const orang = `${m.dewasa} dewasa${m.anak ? `, ${m.anak} anak` : ""}`;
  $("#cetak").replaceChildren(
    el("p", { class: "print-meta", text: `Berangkat dari ${m.titik_awal.nama} · ${orang} · ${m.moda} · anggaran ${rp(m.anggaran)}` }),
    ...r.hari.map((h) => el("section", { class: "print-day" },
      el("h2", { text: `Hari ${h.ke} (${h.nama_hari}), ${jam(h.mulai)}–${jam(h.selesai)}` }), tabelHari(h, true))),
    r.peringatan.length ? el("section", { class: "print-day" }, el("h2", { text: "Catatan" }),
      el("ul", {}, r.peringatan.map((w) => el("li", { text: w })))) : null);
}

function toggleKunci(ke, id) {
  if (state.kunci.some((k) => k.id === id)) {
    state.kunci = state.kunci.filter((k) => k.id !== id);
  } else {
    state.kunci.push({ id, hari: ke });
    const posisi = new Map(); // urutan kunci = urutan hari lalu urutan kunjungan pada rencana yang tampil
    state.rencana.hari.forEach((h) => h.kunjungan.forEach((v, i) => posisi.set(v.id, h.ke * 100 + i)));
    state.kunci.sort((a, b) => posisi.get(a.id) - posisi.get(b.id));
  }
  perbaruiKunci();
}

function perbaruiKunci() {
  const n = state.kunci.length;
  $("#bar-kunci").hidden = n === 0;
  $("#teks-kunci").textContent = `${n} tempat dikunci. Saat kamu buat jadwal lain, tempat ini tetap di harinya.`;
  if (state.rencana) gambarJadwal();
}

// ===================================================================================== peta Leaflet

function ubin(map) {
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
}

function ikonAwal(d) {
  const huruf = el("div", { class: "mk start", text: d.nama.trim()[0].toUpperCase() });
  return L.divIcon({ className: "", html: huruf.outerHTML, iconSize: [28, 28], iconAnchor: [14, 14] });
}

function siapkanPeta() {
  if (peta.rute) return;
  if (typeof L === "undefined") {
    $("#peta").hidden = true;
    $("#peta-gagal").hidden = false;
    return;
  }
  peta.rute = L.map("peta", { scrollWheelZoom: false }).setView([-6.215, 106.845], 11);
  ubin(peta.rute);
  peta.lapis = L.layerGroup().addTo(peta.rute);
  peta.rute.on("focus", () => peta.rute.scrollWheelZoom.enable());
}

function gambarRute() {
  if (!peta.rute || !state.rencana || $("#view-jadwal").hidden) return;
  peta.lapis.clearLayers();
  peta.penanda.clear();
  const r = state.rencana;
  const awal = r.masukan.titik_awal;
  const h = r.hari.find((x) => x.ke === state.tab);
  const titik = [[awal.lat, awal.lng]];
  if (h.kunjungan.length) {
    const jalur = [[awal.lat, awal.lng], ...h.kunjungan.map((v) => [v.lat, v.lng]), [awal.lat, awal.lng]];
    L.polyline(jalur, { color: "#1f6ee6", weight: 3, dashArray: "2 8", lineCap: "round" }).addTo(peta.lapis);
    h.kunjungan.forEach((v, i) => {
      const ikon = L.divIcon({ className: "", html: `<div class="mk">${i + 1}</div>`, iconSize: [28, 28], iconAnchor: [14, 14] });
      const mk = L.marker([v.lat, v.lng], { icon: ikon })
        .bindTooltip(`${i + 1}. ${v.nama}`, { direction: "top", offset: [0, -14] })
        .bindPopup(() => el("div", { class: "pop" }, foto(v), el("h4", { text: `${i + 1}. ${v.nama}` }),
          el("p", { text: `${jam(v.mulai)}–${jam(v.selesai)} · ${v.tiket ? rp(v.tiket) : "gratis"}` }),
          el("button", { type: "button", text: "Lihat di jadwal", onclick: () => fokusJadwal(v.id) })),
        { maxWidth: 240, minWidth: 230 })
        .addTo(peta.lapis);
      peta.penanda.set(v.id, mk);
      titik.push([v.lat, v.lng]);
    });
  }
  L.marker([awal.lat, awal.lng], { icon: ikonAwal(awal), zIndexOffset: 1000 })
    .bindTooltip(`Tempat berangkat: ${awal.nama}`, { direction: "top", offset: [0, -14] })
    .addTo(peta.lapis);
  peta.rute.invalidateSize();
  peta.rute.fitBounds(L.latLngBounds(titik), { padding: [36, 36], maxZoom: 15 });
}

function fokusPeta(id) {
  const mk = peta.penanda.get(id);
  if (!mk) return;
  if (window.matchMedia("(max-width: 1000px)").matches) $("#rute").scrollIntoView({ behavior: "smooth", block: "center" });
  peta.rute.flyTo(mk.getLatLng(), 15, { duration: 0.6 });
  setTimeout(() => mk.openPopup(), 650);
}

function fokusJadwal(id) {
  const baris = document.getElementById(`tempat-${id}`);
  if (!baris) return;
  baris.scrollIntoView({ behavior: "smooth", block: "center" });
}

// ===================================================================================== detail perhitungan GA

function gambarGA(r) {
  const g = r.ga;
  const v = g.riwayat_nilai;
  const chart = $("#konvergensi");
  const W = chart.clientWidth || 900;
  const H = 190;
  const P = { l: 44, r: 10, t: 12, b: 26 };
  chart.setAttribute("viewBox", `0 0 ${W} ${H}`);
  chart.replaceChildren();
  if (v.length) {
    const lo = Math.min(...v);
    const hi = Math.max(...v);
    const span = hi - lo || 1;
    const x = (i) => P.l + (i / Math.max(1, v.length - 1)) * (W - P.l - P.r);
    const y = (val) => H - P.b - ((val - lo) / span) * (H - P.t - P.b);
    for (const val of [lo, (lo + hi) / 2, hi]) {
      chart.append(svg("line", { class: "grid", x1: P.l, x2: W - P.r, y1: y(val), y2: y(val) }));
      const t = svg("text", { x: P.l - 8, y: y(val) + 4, "text-anchor": "end" });
      t.textContent = angka(val);
      chart.append(t);
    }
    const garis = v.map((val, i) => `${x(i)},${y(val)}`).join(" ");
    chart.append(svg("polygon", { class: "area", points: `${P.l},${H - P.b} ${garis} ${x(v.length - 1)},${H - P.b}` }));
    chart.append(svg("polyline", { class: "line", points: garis }));
    const bi = Math.min(v.length - 1, Math.max(0, g.generasi_terbaik - 1));
    chart.append(svg("circle", { class: "best", cx: x(bi), cy: y(v[bi]), r: 5 }));
    for (const [teks, tx, anchor] of [["Generasi 1", P.l, "start"], [`Generasi ${v.length}`, W - P.r, "end"]]) {
      const t = svg("text", { x: tx, y: H - 6, "text-anchor": anchor });
      t.textContent = teks;
      chart.append(t);
    }
  }
  const f = r.fitness;
  const berhenti = g.berhenti === "stagnasi" ? "100 generasi tanpa perbaikan" : "batas generasi";
  const isi = [
    ["Generasi dijalankan", `${g.generasi} (${berhenti})`],
    ["Terbaik di generasi", String(g.generasi_terbaik)],
    ["Jumlah dekode", g.dekode.toLocaleString("id-ID")],
    ["Waktu proses", `${angka(g.detik, 1)} detik`],
    ["Nilai sebelum pencarian lokal", angka(g.nilai_sebelum_ls)],
    ["Nilai minat akhir", angka(r.ringkasan.nilai)],
    ["Kandidat setelah disaring", String(r.masukan.kandidat)],
    ["F = (W, −U, V, −J, −B)", `(${f[0]}, ${f[1]}, ${angka(f[2], 3)}, ${f[3].toLocaleString("id-ID")}, ${f[4].toLocaleString("id-ID")})`],
  ];
  $("#info-ga").replaceChildren(...isi.map(([k, val]) => el("div", {}, el("dt", { text: k }), el("dd", { text: val }))));
}

// ===================================================================================== mulai

async function mulai() {
  window.addEventListener("hashchange", arahkan);
  try {
    state.data = await (await fetch("/api/data")).json();
  } catch (err) {
    tampilkanGalat({ jenis: "server", alasan: "data tempat tidak bisa dimuat; buka halaman ini lewat python app.py" });
    arahkan();
    return;
  }
  for (const d of state.data.destinasi) state.byId.set(d.id, d);
  for (const t of state.data.tag) state.labelTag[t.kode] = t.label;
  isiForm();
  siapkanGaleri();
  gambarGaleri();
  $(".ga").addEventListener("toggle", () => { if (state.rencana) gambarGA(state.rencana); });
  window.addEventListener("beforeprint", () => { if (state.rencana) gambarCetak(); });
  arahkan();
}

mulai();
