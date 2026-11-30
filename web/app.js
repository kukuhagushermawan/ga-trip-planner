"use strict";
/*
 * Jakarta Trip Planner - logika halaman
 *
 *   1. Muat /api/data (kandidat, tag, moda, nilai bawaan), isi form dan galeri destinasi.
 *   2. Kumpulkan form menjadi kamus masukan (bentuknya sama dengan ga/masukan.py).
 *   3. Kirim ke /api/rencana. Tampilkan rencana, atau alasan dan saran jika pra-cek gagal.
 *   4. Gambar rencana: ringkasan, jadwal per hari dengan foto, peta Leaflet, dan proses GA.
 *   5. Simpan sebagian: tempat yang disimpan dikirim sebagai "kunci", lalu GA mencari ulang sisanya.
 *
 * Teks dari data selalu dimasukkan lewat textContent. innerHTML hanya dipakai untuk ikon SVG tetap.
 */

// ===================================================================================== konstanta

const WARNA_HARI = ["#d1495b", "#2e6fdb", "#2a9d6f", "#e09f3e", "#7b5ea7", "#1c8a99", "#c4577f"];
const HARI_PENDEK = ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"];
const PER_HALAMAN = 12;
const TITIK_POPULER = [["ID007", "Monas"], ["ID133", "Kota Tua"], ["ID040", "Ancol"], ["ID119", "TMII"]];

const IKON = {
  home: '<svg viewBox="0 0 24 24"><path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/></svg>',
  museum: '<svg viewBox="0 0 24 24"><path d="M3 9l9-5 9 5M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 20h18"/></svg>',
  alam: '<svg viewBox="0 0 24 24"><path d="M12 3l6 9h-3l4 6H5l4-6H6z"/><path d="M12 18v3"/></svg>',
  pantai: '<svg viewBox="0 0 24 24"><path d="M3 15c2 0 2-1.5 4.5-1.5S9.5 15 12 15s2-1.5 4.5-1.5S18.5 15 21 15M3 19c2 0 2-1.5 4.5-1.5S9.5 19 12 19s2-1.5 4.5-1.5S18.5 19 21 19"/><circle cx="16" cy="7" r="3"/></svg>',
  hiburan: '<svg viewBox="0 0 24 24"><circle cx="12" cy="10" r="6"/><path d="M12 4v12M6 10h12M8 21l4-5 4 5"/></svg>',
  seni: '<svg viewBox="0 0 24 24"><path d="M12 3a9 9 0 1 0 0 18c1.5 0 2-1 2-2s-1-1.5-1-2.5 1-1.5 2-1.5h2a4 4 0 0 0 4-4c0-4.4-4-8-9-8z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7" r="1"/></svg>',
};
const IKON_TAG = {
  museum: "museum", history: "museum", outdoors: "alam", beach: "pantai",
  "amusement-park": "hiburan", "kids-friendly": "hiburan", "art-and-culture": "seni", "local-favorite": "seni",
};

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
  kunci: [], // [{id, hari}] urut menurut hari lalu urutan kunjungan
  tab: 0, // 0 = semua hari, 1..D = hari tertentu
  galeri: { tag: "", q: "", tampil: PER_HALAMAN },
};

const peta = { map: null, rute: null, kandidat: null, penanda: new Map(), batas: null };

// ===================================================================================== utilitas

const $ = (sel) => document.querySelector(sel);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k === "icon") node.insertAdjacentHTML("afterbegin", IKON[v]);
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
const jam = (m) => `${pad(Math.floor(m / 60))}.${pad(m % 60)}`;
const rp = (x) => "Rp" + Math.round(x).toLocaleString("id-ID");
const km = (m) => (m / 1000).toLocaleString("id-ID", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + " km";
const angka = (x, d = 2) => Number(x).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const kapital = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
const labelTag = (t) => state.labelTag[t] || t;
const warna = (ke) => WARNA_HARI[(ke - 1) % WARNA_HARI.length];

function lama(menit) {
  if (menit < 60) return `${menit} menit`;
  const j = Math.floor(menit / 60);
  const m = menit % 60;
  return m ? `${j} jam ${m} menit` : `${j} jam`;
}

function jamBuka(rentang) {
  if (!rentang) return "tutup";
  const [a, b] = rentang;
  return a === 0 && b === 1440 ? "24 jam" : `${jam(a)}–${jam(b)}`;
}

/* Foto tempat. Jika URL kosong atau gagal dimuat, diganti bidang warna dengan ikon jenis tempatnya. */
function foto(d, kelas = "") {
  const wadah = el("div", { class: `ph ${kelas}` });
  const cadangan = () => {
    wadah.classList.add("empty");
    wadah.replaceChildren();
    wadah.insertAdjacentHTML("afterbegin", IKON[IKON_TAG[d.tags[0]] || "museum"]);
    wadah.append(el("span", { text: "Foto belum tersedia" }));
  };
  if (!d.foto) {
    cadangan();
    return wadah;
  }
  wadah.append(el("img", {
    src: d.foto, alt: d.nama, loading: "lazy", referrerpolicy: "no-referrer", decoding: "async",
    onerror: cadangan,
    // sebagian situs mengirim gambar pengganti kecil (mis. 120x90) untuk foto yang sudah dihapus
    onload: (e) => { if (e.target.naturalWidth <= 120) cadangan(); },
  }));
  return wadah;
}

const kreditFoto = (d) => (d.foto ? `Foto: ${d.foto_kredit}` : "");

// ===================================================================================== form

function isiForm() {
  const d = state.data;
  const b = d.bawaan;

  d.hari.forEach((h) => $("#hari-mulai").append(el("option", { value: h, text: kapital(h) })));
  $("#hari-mulai").value = b.hari_mulai;
  $("#hari").value = b.hari;
  $("#jam-mulai").value = b.jam[0];
  $("#jam-selesai").value = b.jam[1];
  $("#dewasa").value = b.dewasa;
  $("#anak").value = b.anak;
  $("#anggaran").value = Number(b.anggaran).toLocaleString("id-ID");

  for (const m of d.moda) {
    const keterangan = m.kode === "taksi"
      ? `${rp(m.per_km)} per km, kapasitas hingga ${m.kapasitas} orang.`
      : `Perkiraan bensin ${rp(m.per_km)} per km, parkir ${rp(m.parkir)}, kapasitas ${m.kapasitas} orang.`;
    $("#moda").append(el("button", {
      type: "button", class: "mode", role: "radio", "data-moda": m.kode, "aria-checked": "false",
      onclick: () => pilihModa(m.kode),
    }, el("span", {}, el("strong", { text: m.nama }), el("small", { text: keterangan })),
    el("span", { class: "dot" })));
  }
  pilihModa(b.moda);

  for (const t of d.tag) {
    const nilai = el("output", { class: "value", text: "0" });
    const geser = el("input", {
      type: "range", min: "0", max: "1", step: "0.1", value: "0", "aria-label": `Minat ${t.label}`,
      oninput: (e) => aturMinat(t.kode, Number(e.target.value), nilai, e.target),
    });
    $("#minat").append(el("div", { class: "interest" },
      el("span", { class: "name" }, t.label, el("span", { class: "count", text: `${t.jumlah} tempat` })),
      geser, nilai));
  }

  buatPicker($('[data-picker="titik_awal"]'), (x) => aturTitikAwal(x.id), true);
  $("#pilihan-cepat").replaceChildren(el("span", { text: "Pilihan populer:" }),
    ...TITIK_POPULER.filter(([id]) => state.byId.has(id)).map(([id, nama]) =>
      el("button", { type: "button", "data-id": id, text: nama, onclick: () => aturTitikAwal(id) })));
  buatPicker($('[data-picker="wajib"]'), (x) => tambahDaftar("wajib", x.id));
  buatPicker($('[data-picker="hindari"]'), (x) => tambahDaftar("hindari", x.id));
  aturTitikAwal(b.titik_awal);

  $("#jam-beda").addEventListener("change", aturJamPerHari);
  $("#hari").addEventListener("change", aturJamPerHari);
  $("#anggaran").addEventListener("input", (e) => {
    const digit = e.target.value.replace(/\D/g, "");
    e.target.value = digit ? Number(digit).toLocaleString("id-ID") : "";
  });
  $("#form").addEventListener("submit", (e) => { e.preventDefault(); kirim(); });
  $("#cari-ulang").addEventListener("click", () => kirim(true));
  $("#buat-ulang").addEventListener("click", () => kirim(true));
  $("#lihat-rute").addEventListener("click", () => $("#rute").scrollIntoView({ behavior: "smooth", block: "center" }));
  $("#simpan-jadwal").addEventListener("click", () => {
    if (state.tab !== 0) pilihTab(0); // cetak semua hari, bukan hanya tab yang sedang dibuka
    window.print();
  });
  $("#lepas-kunci").addEventListener("click", () => { state.kunci = []; perbaruiKunci(); });
}

function pilihModa(kode) {
  state.moda = kode;
  for (const b of document.querySelectorAll(".mode")) b.setAttribute("aria-checked", String(b.dataset.moda === kode));
}

function aturMinat(tag, nilai, keluaran, geser) {
  if (nilai > 0) state.minat[tag] = nilai;
  else delete state.minat[tag];
  keluaran.textContent = angka(nilai, nilai % 1 ? 1 : 0);
  geser.style.setProperty("--isi", `${nilai * 100}%`);
}

function aturTitikAwal(id) {
  const d = state.byId.get(id);
  state.titikAwal = d ? d.id : null;
  $("#titik-awal").value = d ? d.nama : "";
  $("#titik-awal").classList.remove("invalid");
  for (const b of document.querySelectorAll("#pilihan-cepat button")) b.setAttribute("aria-pressed", String(b.dataset.id === state.titikAwal));
  $("#pratinjau-awal").replaceChildren(d ? el("div", { class: "start-card" },
    foto(d),
    el("div", {}, el("strong", { text: d.nama }), el("small", { text: d.tags.map(labelTag).join(" · ") }))) : "");
  gambarGaleri();
}

function aturJamPerHari() {
  const beda = $("#jam-beda").checked;
  const wadah = $("#jam-per-hari");
  $("#jam-sama").hidden = beda;
  wadah.hidden = !beda;
  if (!beda) return;
  const n = Math.max(1, Math.min(7, Number($("#hari").value) || 1));
  const sebelumnya = [...wadah.querySelectorAll(".row")].map((r) => [r.querySelector(".mulai").value, r.querySelector(".selesai").value]);
  wadah.replaceChildren(...Array.from({ length: n }, (_, i) => {
    const [a, b] = sebelumnya[i] || [$("#jam-mulai").value, $("#jam-selesai").value];
    return el("div", { class: "row" },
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

/* Kolom cari tempat dengan daftar pilihan bergambar. tunggal = true untuk titik awal. */
function buatPicker(root, onPick, tunggal = false) {
  const input = root.querySelector("input");
  const list = root.querySelector(".options");
  let hasil = [];
  let aktif = -1;

  const tutup = () => { list.hidden = true; aktif = -1; };

  function cari() {
    const q = input.value.trim().toLowerCase();
    const awalan = (d) => (d.nama.toLowerCase().startsWith(q) ? 0 : 1);
    hasil = state.data.destinasi
      .filter((d) => !q || d.nama.toLowerCase().includes(q) || d.id.toLowerCase() === q)
      .sort((a, b) => awalan(a) - awalan(b) || a.nama.localeCompare(b.nama))
      .slice(0, 8);
    aktif = hasil.length ? 0 : -1;
    gambar();
    list.hidden = false;
  }

  function gambar() {
    if (!hasil.length) {
      list.replaceChildren(el("li", { class: "none", text: "Tempat dengan nama itu tidak ditemukan" }));
      return;
    }
    list.replaceChildren(...hasil.map((d, i) => el("li", {
      class: i === aktif ? "active" : null,
      onmousedown: (e) => { e.preventDefault(); pilih(i); },
    }, foto(d), el("div", {}, el("strong", { text: d.nama }),
      el("small", { text: `${d.tags.map(labelTag).join(", ")} · ${d.tiket ? rp(d.tiket) : "gratis"}` })))));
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

function masukan() {
  const jamHari = $("#jam-beda").checked
    ? [...document.querySelectorAll("#jam-per-hari .row")].map((r) => [r.querySelector(".mulai").value, r.querySelector(".selesai").value])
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

// ===================================================================================== galeri destinasi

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
  const daftar = state.data.destinasi
    .filter((d) => (!tag || d.tags.includes(tag)) && (!q || d.nama.toLowerCase().includes(q)))
    .sort((a, b) => Boolean(b.foto) - Boolean(a.foto) || a.nama.localeCompare(b.nama)); // yang berfoto lebih dulu
  const kartu = daftar.slice(0, tampil).map((d) => {
    const aksi = [
      ["Mulai dari sini", state.titikAwal === d.id, () => aturTitikAwal(d.id)],
      ["Wajib dikunjungi", state.wajib.includes(d.id), () => tambahDaftar("wajib", d.id)],
      ["Lewati", state.hindari.includes(d.id), () => tambahDaftar("hindari", d.id)],
    ];
    return el("article", { class: "card" },
      el("figure", {}, foto(d), el("figcaption", { text: kreditFoto(d) || " " })),
      el("h3", { text: d.nama }),
      el("p", { class: "meta", text: `${d.tags.map(labelTag).join(" · ")} · ${d.tiket ? rp(d.tiket) : "Gratis"} · ${lama(d.durasi)}` }),
      el("div", { class: "btns" }, aksi.map(([label, aktif, fn]) =>
        el("button", { type: "button", "aria-pressed": String(aktif), text: label, onclick: fn }))));
  });
  $("#galeri").replaceChildren(...(kartu.length ? kartu : [el("p", { class: "cards-empty", text: "Belum ada destinasi yang cocok dengan pencarianmu." })]));
  $("#lebih-banyak").hidden = daftar.length <= tampil;
  $("#lebih-banyak").textContent = `Lihat Semua ${daftar.length} Destinasi`;
}

// ===================================================================================== kirim

function tampil(id) {
  $("#hasil").hidden = false;
  for (const x of ["memuat", "galat", "rencana"]) $(`#${x}`).hidden = x !== id;
}

/* Cek isian sederhana di peramban supaya kesalahan ketik langsung terlihat di dekat kolomnya. */
function cekIsian() {
  for (const f of document.querySelectorAll("#form .invalid")) f.classList.remove("invalid");
  const salah = [];
  const tandai = (sel, pesan) => { $(sel).classList.add("invalid"); salah.push([sel, pesan]); };
  if (!state.titikAwal) tandai("#titik-awal", "Pilih lokasi awal dari daftar.");
  const hari = Number($("#hari").value);
  if (!(hari >= 1 && hari <= 7)) tandai("#hari", "Jumlah hari antara 1 sampai 7.");
  const pasangan = $("#jam-beda").checked
    ? [...document.querySelectorAll("#jam-per-hari .row")].map((r) => [r.querySelector(".mulai"), r.querySelector(".selesai")])
    : [[$("#jam-mulai"), $("#jam-selesai")]];
  for (const [a, b] of pasangan) {
    if (!a.value || !b.value || b.value <= a.value) {
      b.classList.add("invalid");
      salah.push([null, "Jam selesai harus lebih lambat dari jam mulai."]);
      break;
    }
  }
  if (!(Number($("#dewasa").value) >= 1)) tandai("#dewasa", "Minimal ada 1 orang dewasa.");
  if (!(Number($("#anggaran").value.replace(/\D/g, "")) > 0)) tandai("#anggaran", "Isi total anggarannya dulu.");
  const mn = $("#min-hari").value;
  const mx = $("#maks-hari").value;
  if (mn !== "" && mx !== "" && Number(mn) > Number(mx)) tandai("#min-hari", "Jumlah tempat paling sedikit tidak boleh melebihi paling banyak.");
  const kotak = $("#cek-isian");
  kotak.hidden = !salah.length;
  kotak.textContent = salah.map(([, p]) => p).join(" ");
  if (salah.length) {
    const pertama = document.querySelector("#form .invalid");
    pertama.scrollIntoView({ behavior: "smooth", block: "center" });
    pertama.focus({ preventScroll: true });
  }
  return !salah.length;
}

async function kirim(ulang = false) {
  if (!cekIsian()) return;
  const tombol = $("#tombol");
  tombol.disabled = true;
  $("#cari-ulang").disabled = true;
  tombol.textContent = "Sedang menyusun…";
  for (const b of document.querySelectorAll("#buat-ulang, #cari-ulang")) b.disabled = true;
  tampil("memuat");
  $("#hasil").scrollIntoView({ behavior: "smooth" });
  const mulai = performance.now();
  try {
    const res = await fetch("/api/rencana", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      // "Buat Ulang Jadwal" memakai benih acak supaya algoritma genetika memberi susunan alternatif
      body: JSON.stringify(ulang ? { ...masukan(), ga: { seed: Math.floor(Math.random() * 1e6) } } : masukan()),
    });
    const hasil = await res.json();
    if (hasil.ok) {
      tampilkanRencana(hasil.rencana);
      $("#status-teks").textContent = `Jadwal selesai disusun dalam ${angka((performance.now() - mulai) / 1000, 1)} detik.`;
    } else {
      tampilkanGalat(hasil);
      $("#status-teks").textContent = "Jadwal belum bisa dibuat. Penjelasannya ada di bawah.";
    }
  } catch (err) {
    tampilkanGalat({ jenis: "server", alasan: "server sedang tidak bisa dihubungi, coba beberapa saat lagi" });
    $("#status-teks").textContent = "Koneksi ke server terputus.";
  } finally {
    tombol.disabled = false;
    $("#cari-ulang").disabled = false;
    tombol.textContent = "Buat Jadwal Perjalanan";
    for (const b of document.querySelectorAll("#buat-ulang, #cari-ulang")) b.disabled = false;
  }
}

function tampilkanGalat(g) {
  const pracek = g.jenis === "pracek";
  const alasan = String(g.alasan || "").replace(/^Masukan tidak valid: /, "").split("; ");
  const isiAlasan = alasan.length > 1
    ? el("ul", {}, alasan.map((a) => el("li", { text: kapital(a) + "." })))
    : kapital(alasan[0]) + ".";
  $("#galat").replaceChildren(
    el("p", { class: "kicker", text: "Belum bisa disusun", title: pracek ? `Pra-cek ${g.nomor} dari 8` : null }),
    el("h2", { text: pracek ? "Jadwal perjalanan belum bisa dibuat" : "Ada pengaturan yang perlu diperbaiki" }),
    el("dl", {},
      el("dt", { text: "Kenapa" }), el("dd", {}, isiAlasan),
      g.saran ? [el("dt", { text: "Coba" }), el("dd", { text: kapital(g.saran) + "." })] : null),
    el("a", { class: "btn btn-outline", href: "#plan", text: "Ubah Pengaturan" }),
  );
  state.rencana = null; // rencana lama disembunyikan supaya tidak terbaca sebagai hasil masukan baru
  state.kunci = [];
  tampil("galat");
}

// ===================================================================================== rencana

function tampilkanRencana(r) {
  state.rencana = r;
  state.tab = 0;
  state.kunci = [];
  r.hari.forEach((h) => h.kunjungan.forEach((v) => { if (v.terkunci) state.kunci.push({ id: v.id, hari: h.ke }); }));
  tampil("rencana");
  $("#nav-rencana").hidden = false;

  const m = r.masukan;
  const namaHari = r.hari.map((h) => h.nama_hari);
  const orang = `${m.dewasa} dewasa${m.anak ? ` dan ${m.anak} anak` : ""}`;
  const minat = Object.entries(m.minat)
    .sort((a, b) => b[1] - a[1]).map(([t]) => labelTag(t).toLowerCase()).join(", ");
  const kendaraan = m.kendaraan > 1 ? ` (${m.kendaraan} kendaraan)` : "";
  const kapan = m.hari > 1 ? `${m.hari} hari, ${namaHari[0]} sampai ${namaHari.at(-1)}` : `1 hari, ${namaHari[0]}`;
  $("#meta-rencana").textContent = `${kapan} · ${orang} · ${m.moda}${kendaraan} · Lokasi awal: ${m.titik_awal.nama}`
    + (m.minat_bawaan ? "" : ` · Preferensi: ${minat}`);

  gambarRingkasan(r);
  $("#kotak-peringatan").hidden = !r.peringatan.length;
  $("#peringatan").replaceChildren(...r.peringatan.map((w) => el("li", { text: w })));
  $("#tab-hari").replaceChildren(
    el("button", { type: "button", role: "tab", "aria-selected": "true", text: "Semua hari", onclick: () => pilihTab(0) }),
    ...r.hari.map((h) => el("button", { type: "button", role: "tab", "aria-selected": "false", onclick: () => pilihTab(h.ke) },
      el("i", { style: `background:${warna(h.ke)}` }), `Hari ${h.ke} · ${h.nama_hari}`)),
  );

  perbaruiKunci();
  siapkanPeta();
  gambarRute();
  gambarGA(r);
}

function gambarRingkasan(r) {
  const m = r.masukan;
  const s = r.ringkasan;
  const stat = (judul, nilai, kecil) => el("div", {}, el("dt", { text: judul }), el("dd", {}, nilai, el("small", { text: kecil })));
  const tempuh = r.hari.reduce((n, h) => n + h.kunjungan.reduce((x, v) => x + v.ruas.tempuh, 0) + (h.pulang ? h.pulang.tempuh : 0), 0);
  const perHari = r.hari.map((h) => `${h.kunjungan.length}`).join(" · ");
  $("#ringkasan").replaceChildren(
    stat("Estimasi Biaya", rp(s.biaya), `sisa ${rp(s.sisa)} dari total anggaran`),
    stat("Total Jarak Perjalanan", km(s.jarak_m), "termasuk perjalanan pulang"),
    stat("Perkiraan Waktu Tempuh", lama(tempuh), "total waktu di jalan"),
    stat("Destinasi Pilihan", String(s.tempat), (r.hari.length > 1 ? `${perHari} per hari` : "dalam 1 hari")
      + (s.wajib_total ? ` · ${s.wajib_masuk} dari ${s.wajib_total} wajib` : ` · nilai minat ${angka(s.nilai)}`)),
  );

  const rinci = s.rincian_biaya;
  const bagian = [["Tiket", rinci.tiket, "#1d1d27"], ["Transportasi", rinci.transport, "#e09f3e"], ["Parkir", rinci.parkir, "#2a9d6f"]];
  const lebar = (x) => `${Math.max(0, (x / m.anggaran) * 100)}%`;
  $("#anggaran-bar").replaceChildren(
    el("div", { class: "budget-bar", role: "img", "aria-label": "Pemakaian anggaran" },
      bagian.filter(([, x]) => x > 0).map(([n, x, c]) => el("i", { style: `width:${lebar(x)};background:${c}`, title: `${n} ${rp(x)}` }))),
    el("div", { class: "budget-legend" },
      bagian.map(([n, x, c]) => el("span", {}, el("i", { style: `background:${c}` }), `${n} ${rp(x)}`)),
      el("span", {}, el("i", { style: "background:#e6e5ee" }), `Sisa anggaran ${rp(s.sisa)}`)));
}

function pilihTab(ke) {
  state.tab = ke;
  [...$("#tab-hari").children].forEach((b, i) => b.setAttribute("aria-selected", String(i === ke)));
  gambarJadwal();
  gambarRute();
}

function gambarJadwal() {
  const r = state.rencana;
  const awal = r.masukan.titik_awal.nama;
  const hari = r.hari.filter((h) => state.tab === 0 || h.ke === state.tab);

  $("#jadwal").replaceChildren(...hari.map((h) => {
    const info = h.kunjungan.length
      ? `${jam(h.mulai)}–${jam(h.selesai)} · ${h.kunjungan.length} tempat · ${km(h.jarak_m)} · ${rp(h.biaya)}`
      : `${jam(h.mulai)}–${jam(h.selesai)}`;
    const kepala = el("header", { class: "day-head" },
      el("h3", { style: `color:${warna(h.ke)}` }, `Hari ${h.ke}`, el("span", { text: h.nama_hari })),
      el("p", { text: info }));
    if (!h.kunjungan.length) {
      const teks = h.dilewati ? "Tidak ada tempat yang muat pada jam hari ini, jadi hari ini dilewati."
        : "Tidak ada kunjungan pada hari ini.";
      return el("section", { class: "day" }, kepala, el("p", { class: "day-empty", text: teks }));
    }
    const baris = [barisDasar(jam(h.mulai), `Berangkat dari ${awal}`, "lokasi awal")];
    h.kunjungan.forEach((v, i) => {
      baris.push(barisRuas(v.ruas));
      baris.push(barisTempat(h, v, i + 1));
    });
    baris.push(barisRuas(h.pulang));
    baris.push(barisDasar(jam(h.pulang.jam), `Kembali ke ${awal}`, `total ${lama(h.pulang.jam - h.mulai)} perjalanan hari ini`));
    return el("section", { class: "day" }, kepala, el("ol", { class: "timeline" }, baris));
  }));
}

function barisDasar(waktu, teks, sub) {
  return el("li", { class: "base" },
    el("time", { text: waktu }),
    el("span", { class: "home", icon: "home" }),
    el("span", {}, teks, el("small", { text: sub })));
}

function barisRuas(x) {
  const isi = x.jarak_m === 0 && x.tempuh === 0 ? "Masih di lokasi yang sama"
    : `${x.tempuh} menit perjalanan · ${km(x.jarak_m)} · ${x.biaya ? rp(x.biaya) : "tanpa biaya"}`;
  return el("li", { class: "leg", text: isi });
}

function barisTempat(h, v, no) {
  const disimpan = state.kunci.some((k) => k.id === v.id);
  const gambar = foto(v);
  gambar.append(el("span", { class: "num", style: `background:${warna(h.ke)}`, text: no }));
  const label = [
    ...v.tags.map((t) => el("span", { class: "tag", text: labelTag(t) })),
    v.wajib && !v.terkunci ? el("span", { class: "tag must", text: "Wajib dikunjungi" }) : null,
    v.terkunci ? el("span", { class: "tag saved", text: "Dikunci" }) : null,
    v.tunggu ? el("span", { class: "tag wait", text: `Tiba ${v.tunggu} menit sebelum buka` }) : null,
  ];
  const fakta = [
    ["Tiba", jam(v.tiba)],
    ["Lama kunjungan", lama(v.selesai - v.mulai)],
    ["Tiket", v.tiket ? rp(v.tiket) : "gratis"],
    ["Parkir", v.parkir ? rp(v.parkir) : "-"],
    ["Skor minat", angka(v.minat, 2)],
    ["Jam buka", jamBuka(v.jam_buka)],
  ];
  return el("li", { class: "stop", id: `tempat-${v.id}` },
    el("figure", {}, gambar, el("figcaption", { text: kreditFoto(v) })),
    el("div", {},
      el("p", { class: "when" }, `${jam(v.mulai)}–${jam(v.selesai)}`),
      el("h4", { text: v.nama }),
      el("div", { class: "tags" }, label),
      el("dl", { class: "facts" }, fakta.map(([k, x]) => el("div", {}, el("dt", { text: k }), el("dd", { text: x })))),
      el("p", { class: "why", text: `${v.alasan}.` }),
      el("div", { class: "actions" },
        el("button", { type: "button", class: "link-btn", text: "Lihat di peta", onclick: () => fokusPeta(v.id) }),
        el("button", {
          type: "button", class: "link-btn", "aria-pressed": String(disimpan),
          title: "Destinasi ini tetap di hari yang sama saat jadwal dibuat ulang",
          text: disimpan ? "Terkunci" : "Kunci destinasi ini",
          onclick: () => toggleKunci(h.ke, v.id),
        }))));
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
  $("#judul-kunci").textContent = `${n} destinasi dikunci`;
  if (state.rencana) gambarJadwal();
}

// ===================================================================================== peta Leaflet

function siapkanPeta() {
  if (peta.map) {
    peta.map.invalidateSize();
    return;
  }
  if (typeof L === "undefined") {
    $("#peta-gagal").hidden = false;
    $("#legenda").hidden = true;
    return;
  }
  peta.map = L.map("peta", { zoomControl: false, scrollWheelZoom: false }).setView([-6.215, 106.845], 11);
  L.control.zoom({ position: "topright" }).addTo(peta.map);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(peta.map);
  peta.kandidat = L.layerGroup().addTo(peta.map);
  peta.rute = L.layerGroup().addTo(peta.map);
  for (const d of state.data.destinasi) {
    L.circleMarker([d.lat, d.lng], { radius: 4.5, color: "#ffffff", weight: 1.5, fillColor: "#a6a4b8", fillOpacity: 0.95 })
      .bindTooltip(d.nama, { direction: "top", offset: [0, -4] })
      .bindPopup(() => popupKandidat(d), { maxWidth: 260, minWidth: 250 })
      .addTo(peta.kandidat);
  }
  peta.map.on("focus", () => peta.map.scrollWheelZoom.enable());
  new ResizeObserver(() => {
    peta.map.invalidateSize();
    if (peta.batas) peta.map.fitBounds(peta.batas, { padding: [60, 60], maxZoom: 15 });
  }).observe($("#peta"));
}

function popupKandidat(d) {
  return el("div", { class: "pop" }, foto(d),
    el("div", { class: "body" },
      el("h4", { text: d.nama }),
      el("p", { class: "muted", text: `${d.tags.map(labelTag).join(" · ")} · ${d.tiket ? rp(d.tiket) : "gratis"} · ${lama(d.durasi)}` }),
      el("div", { class: "btns" },
        el("button", { type: "button", text: "Wajib dikunjungi", onclick: () => { tambahDaftar("wajib", d.id); peta.map.closePopup(); } }),
        el("button", { type: "button", text: "Lewati", onclick: () => { tambahDaftar("hindari", d.id); peta.map.closePopup(); } }))));
}

function popupKunjungan(h, v, no) {
  return el("div", { class: "pop" }, foto(v),
    el("div", { class: "body" },
      el("p", { class: "muted", text: `Hari ${h.ke} · tempat ke-${no}` }),
      el("h4", { text: v.nama }),
      el("dl", {},
        el("dt", { text: "Waktu" }), el("dd", { text: `${jam(v.mulai)}–${jam(v.selesai)}` }),
        el("dt", { text: "Tiket dan parkir" }), el("dd", { text: v.tiket + v.parkir ? rp(v.tiket + v.parkir) : "gratis" })),
      el("div", { class: "btns" }, el("button", { type: "button", text: "Lihat di jadwal", onclick: () => fokusJadwal(h.ke, v.id) }))));
}

function gambarRute() {
  if (!peta.map) return;
  peta.rute.clearLayers();
  peta.penanda.clear();
  const r = state.rencana;
  const awal = r.masukan.titik_awal;
  const fokus = [[awal.lat, awal.lng]];
  for (const h of r.hari) {
    if (!h.kunjungan.length) continue;
    const aktif = state.tab === 0 || state.tab === h.ke;
    const jalur = [[awal.lat, awal.lng], ...h.kunjungan.map((v) => [v.lat, v.lng]), [awal.lat, awal.lng]];
    L.polyline(jalur, { color: warna(h.ke), weight: aktif ? 4 : 3, opacity: aktif ? 0.9 : 0.15 }).addTo(peta.rute);
    h.kunjungan.forEach((v, i) => {
      const ikon = L.divIcon({ className: "", html: `<div class="mk-stop" style="background:${warna(h.ke)}">${i + 1}</div>`, iconSize: [30, 30], iconAnchor: [15, 15] });
      const mk = L.marker([v.lat, v.lng], { icon: ikon, opacity: aktif ? 1 : 0.3, zIndexOffset: aktif ? 500 : 0 })
        .bindTooltip(`Hari ${h.ke} · ${i + 1}. ${v.nama}`, { direction: "top", offset: [0, -14] })
        .bindPopup(() => popupKunjungan(h, v, i + 1), { maxWidth: 260, minWidth: 250 })
        .addTo(peta.rute);
      peta.penanda.set(v.id, mk);
      if (aktif) fokus.push([v.lat, v.lng]);
    });
  }
  const ikonAwal = L.divIcon({ className: "", html: `<div class="mk-start">${IKON.home}</div>`, iconSize: [34, 34], iconAnchor: [17, 17] });
  L.marker([awal.lat, awal.lng], { icon: ikonAwal, zIndexOffset: 1000 })
    .bindTooltip(`Lokasi awal: ${awal.nama}`, { direction: "top", offset: [0, -16] })
    .addTo(peta.rute);
  peta.batas = L.latLngBounds(fokus);
  peta.map.invalidateSize(); // wadah peta baru saja ditampilkan; ukurannya perlu dibaca ulang
  peta.map.fitBounds(peta.batas, { padding: [60, 60], maxZoom: 15 });

  $("#legenda").replaceChildren(
    el("span", {}, el("strong", { text: "Rute Perjalanan" })),
    el("span", {}, el("i", { class: "lg-start" }), "Lokasi awal"),
    ...r.hari.filter((h) => h.kunjungan.length).map((h) =>
      el("span", {}, el("i", { class: "lg-line", style: `background:${warna(h.ke)}` }), `Hari ${h.ke}`)),
    el("span", {}, el("i", { class: "lg-cand" }), "Destinasi lain"));
}

function fokusPeta(id) {
  const mk = peta.penanda.get(id);
  if (!mk) return;
  if (window.matchMedia("(max-width: 1100px)").matches) $(".plan-map").scrollIntoView({ behavior: "smooth", block: "center" });
  peta.map.flyTo(mk.getLatLng(), 15, { duration: 0.6 });
  setTimeout(() => mk.openPopup(), 650);
}

function fokusJadwal(ke, id) {
  if (state.tab !== 0 && state.tab !== ke) pilihTab(ke);
  const baris = document.getElementById(`tempat-${id}`);
  if (!baris) return;
  baris.scrollIntoView({ behavior: "smooth", block: "center" });
  baris.classList.add("focus");
  setTimeout(() => baris.classList.remove("focus"), 1600);
}

// ===================================================================================== proses GA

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
    ["Terbaik ditemukan di generasi", String(g.generasi_terbaik)],
    ["Jumlah dekode", g.dekode.toLocaleString("id-ID")],
    ["Waktu proses", `${angka(g.detik, 1)} detik`],
    ["Nilai sebelum pencarian lokal", angka(g.nilai_sebelum_ls)],
    ["Nilai akhir", angka(r.ringkasan.nilai)],
    ["Kandidat setelah penyaringan", String(r.masukan.kandidat)],
    ["F = (W, −U, V, −J, −B)", `(${f[0]}, ${f[1]}, ${angka(f[2], 3)}, ${f[3].toLocaleString("id-ID")}, ${f[4].toLocaleString("id-ID")})`],
  ];
  $("#info-ga").replaceChildren(...isi.map(([k, val]) => el("div", {}, el("dt", { text: k }), el("dd", { text: val }))));
}

// ===================================================================================== mulai

async function mulai() {
  try {
    state.data = await (await fetch("/api/data")).json();
  } catch (err) {
    tampilkanGalat({ jenis: "server", alasan: "data destinasi tidak bisa dimuat; buka halaman ini lewat python app.py" });
    return;
  }
  for (const d of state.data.destinasi) state.byId.set(d.id, d);
  for (const t of state.data.tag) state.labelTag[t.kode] = t.label;
  isiForm();
  siapkanGaleri();
  gambarGaleri();
  $(".ga").addEventListener("toggle", () => { if (state.rencana) gambarGA(state.rencana); });
  let tunda;
  window.addEventListener("resize", () => {
    clearTimeout(tunda);
    tunda = setTimeout(() => { if (state.rencana) gambarGA(state.rencana); }, 150);
  });
}

mulai();
