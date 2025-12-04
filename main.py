from flask import Flask, render_template, request, redirect, url_for
import mysql.connector
from dotenv import load_dotenv
load_dotenv()
import os

app = Flask(__name__)

# ============================
# Fungsi menentukan posisi normal akun
# ============================
def normal_position(akun: str) -> str:
    akun_lower = akun.lower()

    # ===== ASET (Debit) ===== 
    if akun_lower.startswith("kas") \
    or akun_lower.startswith("piutang") \
    or akun_lower.startswith("persediaan") \
    or akun_lower.startswith("peralatan") \
    or akun_lower.startswith("tanah") \
    or akun_lower.startswith("bangunan") \
    or akun_lower.startswith("kendaraan"):
        return "debit"

    # ===== BEBAN & HPP (Debit) =====
    if akun_lower.startswith("beban") \
    or akun_lower.startswith("hpp"):
        return "debit"

    # ===== AKUMULASI (Kredit) =====
    if "akumulasi" in akun_lower:
        return "kredit"

    # ===== MODAL / PRIVE (Kredit) =====
    if akun_lower.startswith("modal") \
    or akun_lower.startswith("prive"):
        return "kredit"

    # ===== PENDAPATAN / PENJUALAN (Kredit) =====
    if akun_lower.startswith("penjualan") \
    or akun_lower.startswith("pendapatan"):
        return "kredit"

    return "debit"

# =====================
# KONEKSI DATABASE
# =====================
import os

db = mysql.connector.connect(
    host=os.getenv("MYSQLHOST"),
    user=os.getenv("MYSQLUSER"),
    password=os.getenv("MYSQLPASSWORD"),
    database=os.getenv("MYSQLDATABASE"),
    port=os.getenv("MYSQLPORT")
)


# =====================
# FILTER RUPIAH UNTUK TEMPLATE
# =====================
@app.template_filter('rupiah')
def rupiah(value):
    """Format angka jadi Rupiah, contoh: 10000 -> Rp 10.000"""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        value = 0
    formatted = f"{value:,.0f}"          # 10,000
    formatted = formatted.replace(",", ".")  # 10.000
    return f"Rp {formatted}"


# =====================
# STATUS CLASS (UNTUK DASHBOARD)
# =====================
class Status:
    def __init__(self, **entries):
        self.__dict__.update(entries)


# Dummy login
VALID_EMAIL = "admin@dombizz.com"
VALID_PASSWORD = "admin123"


# =====================
# LOGIN PAGE
# =====================
@app.route("/", methods=["GET", "POST"])
def login():
    message = ""

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()

        if not email or not password:
            return render_template(
                "login.html",
                message="Email dan password harus diisi.",
                error=True
            )

        if email == VALID_EMAIL and password == VALID_PASSWORD:
            return redirect(url_for("dashboard"))
        else:
            return render_template(
                "login.html",
                message="Email atau password salah.",
                error=True
            )

    return render_template("login.html", message="", error=False)


# =====================
# DASHBOARD
# =====================
@app.route("/dashboard")
def dashboard():
    cursor = db.cursor()

    # TRANSAKSI ADA?
    cursor.execute("SELECT COUNT(*) FROM transaksi")
    row = cursor.fetchone()
    transaksi_done = (row[0] or 0) > 0

    # SALDO AWAL ADA?
    cursor.execute("SELECT COUNT(*) FROM saldo_awal")
    row = cursor.fetchone()
    saldo_awal_done = (row[0] or 0) > 0

    # JURNAL ADA?
    cursor.execute("SELECT COUNT(*) FROM jurnal")
    row = cursor.fetchone()
    jurnal_done = (row[0] or 0) > 0

    buku_besar_done = jurnal_done
    neraca_saldo_done = jurnal_done

    # PENYESUAIAN (keterangan ada di tabel transaksi)
    cursor.execute("""
        SELECT COUNT(*)
        FROM jurnal j
        JOIN transaksi t ON t.id = j.transaksi_id
        WHERE t.keterangan = 'Penyesuaian'
    """)
    row = cursor.fetchone()
    penyesuaian_done = (row[0] or 0) > 0

    neraca_saldo_after_done = penyesuaian_done
    labarugi_done = jurnal_done

    status = Status(
        transaksi=transaksi_done,
        saldo_awal=saldo_awal_done,      # dipakai di dashboard.html → status.saldo_awal
        jurnal=jurnal_done,
        bukubesar=buku_besar_done,
        neracasaldo=neraca_saldo_done,
        penyesuaian=penyesuaian_done,
        neracasaldo_after=neraca_saldo_after_done,
        labarugi=labarugi_done
    )

    return render_template("dashboard.html", status=status)


# =====================
# SALDO AWAL (INPUT MANUAL)
# =====================
@app.route("/saldo_awal", methods=["GET", "POST"])
def saldo_awal():
    cursor = db.cursor(dictionary=True)

    if request.method == "POST":
        akun = request.form.get("akun", "").strip()
        saldo_debit = float(request.form.get("saldo_debit") or 0)
        saldo_kredit = float(request.form.get("saldo_kredit") or 0)

        if akun:
            # cek apakah akun sudah ada di saldo_awal
            cursor.execute("SELECT id FROM saldo_awal WHERE akun = %s", (akun,))
            row = cursor.fetchone()

            if row:
                # update kalau sudah ada
                cursor.execute("""
                    UPDATE saldo_awal
                    SET saldo_debit = %s, saldo_kredit = %s
                    WHERE id = %s
                """, (saldo_debit, saldo_kredit, row["id"]))
            else:
                # insert baru
                cursor.execute("""
                    INSERT INTO saldo_awal (akun, saldo_debit, saldo_kredit)
                    VALUES (%s, %s, %s)
                """, (akun, saldo_debit, saldo_kredit))

            db.commit()

        return redirect(url_for("saldo_awal"))

    # tampilkan daftar saldo awal
    cursor.execute("SELECT * FROM saldo_awal ORDER BY akun")
    data = cursor.fetchall()

    return render_template("saldo_awal.html", data=data)


# OPSIONAL: hapus saldo awal
@app.route("/saldo_awal/hapus/<int:id>")
def hapus_saldo_awal(id):
    cursor = db.cursor()
    cursor.execute("DELETE FROM saldo_awal WHERE id = %s", (id,))
    db.commit()
    return redirect(url_for("saldo_awal"))


# =====================
# TAMBAH TRANSAKSI
# =====================
@app.route("/tambah_transaksi", methods=["GET", "POST"])
def tambah_transaksi():
    if request.method == "POST":
        tanggal = request.form["tanggal"]
        keterangan = request.form["keterangan"]

        cursor = db.cursor()

        # Simpan header transaksi
        cursor.execute("""
            INSERT INTO transaksi (tanggal, keterangan)
            VALUES (%s, %s)
        """, (tanggal, keterangan))
        db.commit()

        transaksi_id = cursor.lastrowid

        # Daftar akun
        akun_list = request.form.getlist("akun")
        debit_list = request.form.getlist("debit")
        kredit_list = request.form.getlist("kredit")

        # Simpan jurnal
        for akun, debit, kredit in zip(akun_list, debit_list, kredit_list):
            if akun.strip():
                cursor.execute("""
                    INSERT INTO jurnal (transaksi_id, akun, debit, kredit)
                    VALUES (%s, %s, %s, %s)
                """, (
                    transaksi_id,
                    akun,
                    float(debit) if debit else 0,
                    float(kredit) if kredit else 0
                ))

        db.commit()
        return redirect(url_for("jurnal_umum"))

    return render_template("tambah_transaksi.html")


# =====================
# JURNAL UMUM
# =====================
@app.route("/jurnal_umum")
def jurnal_umum():
    cursor = db.cursor()

    # HANYA transaksi keterangan ≠ Penyesuaian
    cursor.execute("""
        SELECT t.tanggal, t.keterangan, j.akun, j.debit, j.kredit, j.id
        FROM jurnal j
        JOIN transaksi t ON t.id = j.transaksi_id
        WHERE t.keterangan != 'Penyesuaian'
        ORDER BY t.id DESC, j.id ASC
    """)

    data = cursor.fetchall()
    return render_template("jurnal_umum.html", data=data)

# =====================
# HAPUS SATU BARIS JURNAL
# =====================
@app.route("/hapus_transaksi/<int:id>")
def hapus_transaksi(id):
    cursor = db.cursor()
    cursor.execute("DELETE FROM jurnal WHERE id = %s", (id,))
    db.commit()
    return redirect(url_for("jurnal_umum"))


# =====================
# BUKU BESAR
# =====================
@app.route("/buku_besar")
def buku_besar():
    cursor = db.cursor(dictionary=True)

    # ============================
    # 1. Ambil Saldo Awal
    # ============================
    cursor.execute("SELECT akun, saldo_debit, saldo_kredit FROM saldo_awal")
    rows_saldo = cursor.fetchall()

    # Tentukan saldo awal yang benar berdasarkan posisi normal akun
    def normal_position(akun):
        akun = akun.lower()

        if akun.startswith("kas") \
        or akun.startswith("piutang") \
        or akun.startswith("persediaan") \
        or akun.startswith("peralatan") \
        or akun.startswith("beban") \
        or akun.startswith("hpp"):
            return "debit"

        if akun.startswith("penjualan") \
        or akun.startswith("pendapatan") \
        or akun.startswith("modal") \
        or akun.startswith("utang") \
        or "akumulasi" in akun:
            return "kredit"

        return "debit"

    saldo_awal_map = {}
    for r in rows_saldo:
        posisi = normal_position(r["akun"])
        debit = float(r["saldo_debit"] or 0)
        kredit = float(r["saldo_kredit"] or 0)

        if posisi == "debit":
            saldo_awal_map[r["akun"]] = debit - kredit
        else:  # normal kredit
            saldo_awal_map[r["akun"]] = kredit - debit

    # ============================
    # 2. Ambil Jurnal Umum
    # ============================
    cursor.execute("""
        SELECT j.akun, t.tanggal, j.debit, j.kredit
        FROM jurnal j
        JOIN transaksi t ON t.id = j.transaksi_id
        WHERE t.keterangan != 'Penyesuaian'
        ORDER BY t.tanggal, j.id
    """)
    jurnal_umum = cursor.fetchall()

    # ============================
    # 3. Ambil Jurnal Penyesuaian
    # ============================
    cursor.execute("""
        SELECT jp.akun, t.tanggal, jp.debit, jp.kredit
        FROM jurnal_penyesuaian jp
        JOIN transaksi t ON t.id = jp.transaksi_id
        ORDER BY t.tanggal, jp.id
    """)
    jurnal_penyesuaian = cursor.fetchall()

    # Gabungkan semua transaksi
    semua_transaksi = jurnal_umum + jurnal_penyesuaian
    semua_transaksi = sorted(semua_transaksi, key=lambda x: (x["akun"], x["tanggal"]))

    # ============================
    # 4. Hitung Buku Besar
    # ============================
    buku_besar = {}

    for row in semua_transaksi:
        akun = row["akun"]
        debit = float(row["debit"] or 0)
        kredit = float(row["kredit"] or 0)
        posisi = normal_position(akun)

        # buat akun jika belum ada
        if akun not in buku_besar:
            buku_besar[akun] = {
                "saldo_awal": saldo_awal_map.get(akun, 0),
                "data": []
            }

        # saldo sebelumnya
        if buku_besar[akun]["data"]:
            saldo = buku_besar[akun]["data"][-1]["saldo"]
        else:
            saldo = buku_besar[akun]["saldo_awal"]

        # rumus saldo berjalan
        if posisi == "debit":
            saldo = saldo + debit - kredit
        else:  # posisi kredit
            saldo = saldo + kredit - debit

        # simpan ke buku besar
        buku_besar[akun]["data"].append({
            "tanggal": row["tanggal"],
            "debit": debit,
            "kredit": kredit,
            "saldo": saldo
        })

    return render_template("buku_besar.html", buku_besar=buku_besar)

    # ============================
    # 5. Hitung Buku Besar
    # ============================
    buku_besar = {}

    for row in semua_transaksi:
        akun = row["akun"]
        debit = float(row["debit"] or 0)
        kredit = float(row["kredit"] or 0)
        posisi = normal_position(akun)

        # buat akun jika belum ada
        if akun not in buku_besar:
            buku_besar[akun] = {
                "saldo_awal": saldo_awal_map.get(akun, 0),
                "data": []
            }

        # saldo sebelumnya
        if buku_besar[akun]["data"]:
            saldo = buku_besar[akun]["data"][-1]["saldo"]
        else:
            saldo = buku_besar[akun]["saldo_awal"]

        # ===== rumus saldo berjalan yang benar =====
        if posisi == "debit":
            saldo = saldo + debit - kredit
        else:  # posisi kredit
            saldo = saldo + kredit - debit

        # simpan row buku besar
        buku_besar[akun]["data"].append({
            "tanggal": row["tanggal"],
            "debit": debit,
            "kredit": kredit,
            "saldo": saldo
        })

    # ============================
    # 6. Kirim ke HTML
    # ============================
    return render_template("buku_besar.html", buku_besar=buku_besar)

# =====================
# NERACA SALDO
# =====================
@app.route("/neraca_saldo")
def neraca_saldo():
    cursor = db.cursor(dictionary=True)

    # 1. Ambil saldo awal semua akun
    cursor.execute("SELECT akun, saldo_debit, saldo_kredit FROM saldo_awal")
    rows_saldo = cursor.fetchall()

    saldo_awal_map = {}
    for row in rows_saldo:
        sd = float(row["saldo_debit"] or 0)
        sk = float(row["saldo_kredit"] or 0)
        saldo_awal_map[row["akun"]] = sd - sk

    # 2. Ambil jurnal NON-PENYESUAIAN saja
    cursor.execute("""
        SELECT j.akun, j.debit, j.kredit, t.keterangan
        FROM jurnal j
        JOIN transaksi t ON t.id = j.transaksi_id
        WHERE t.keterangan != 'Penyesuaian'
        ORDER BY j.akun, t.tanggal, j.id
    """)
    rows_jurnal = cursor.fetchall()

    buku_besar = {}

    for row in rows_jurnal:
        akun = row["akun"]
        debit = float(row["debit"] or 0)
        kredit = float(row["kredit"] or 0)

        # 3. BEBAN PENYUSUTAN ABAIKAN TOTAL (tidak masuk Neraca Saldo)
        if "beban penyusutan" in akun.lower():
            continue

        # 4. AKUMULASI PENYUSUTAN pakai saldo awal saja
        if "akumulasi penyusutan" in akun.lower():
            if akun not in buku_besar:
                buku_besar[akun] = saldo_awal_map.get(akun, 0)
            continue

        # 5. Akun lainnya → saldo awal + jurnal normal
        if akun not in buku_besar:
            buku_besar[akun] = saldo_awal_map.get(akun, 0)

        buku_besar[akun] += debit - kredit

    # 6. Tambahkan akun yang hanya punya saldo awal
    for akun, sa in saldo_awal_map.items():
        if akun not in buku_besar:
            buku_besar[akun] = sa

    # 7. Siapkan data ke neraca saldo (debit / kredit)
    saldo = []
    total_debit = 0
    total_kredit = 0

    for akun, akhir in buku_besar.items():
        # Akun beban penyusutan tetap tidak dimasukkan
        if "beban penyusutan" in akun.lower():
            continue

        if akhir > 0:
            debit = akhir
            kredit = 0
        else:
            debit = 0
            kredit = abs(akhir)

        total_debit += debit
        total_kredit += kredit

        saldo.append((akun, debit, kredit))

    return render_template(
        "neraca_saldo.html",
        saldo=saldo,
        total_debit=total_debit,
        total_kredit=total_kredit
    )

# =====================
# JURNAL PENYESUAIAN
# =====================
@app.route("/jurnal_penyesuaian", methods=["GET", "POST"])
def jurnal_penyesuaian():
    if request.method == "POST":
        tanggal = request.form["tanggal"]

        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO transaksi (tanggal, keterangan)
            VALUES (%s, 'Penyesuaian')
        """, (tanggal,))
        transaksi_id = cursor.lastrowid

        akun_list = request.form.getlist("akun")
        debit_list = request.form.getlist("debit")
        kredit_list = request.form.getlist("kredit")

        for akun, d, k in zip(akun_list, debit_list, kredit_list):
            if akun.strip():
                cursor.execute("""
                    INSERT INTO jurnal_penyesuaian (transaksi_id, akun, debit, kredit)
                    VALUES (%s, %s, %s, %s)
                """, (transaksi_id, akun, float(d or 0), float(k or 0)))

        db.commit()
        return redirect(url_for("jurnal_penyesuaian_list"))

    return render_template("jurnal_penyesuaian.html")

@app.route("/jurnal_penyesuaian_list")
def jurnal_penyesuaian_list():
    cursor = db.cursor()

    cursor.execute("""
    SELECT t.tanggal, jp.akun, jp.debit, jp.kredit, jp.id
    FROM jurnal_penyesuaian jp
    JOIN transaksi t ON t.id = jp.transaksi_id
    ORDER BY t.tanggal ASC, jp.id ASC
""")

    data = cursor.fetchall()

    return render_template("jurnal_penyesuaian_list.html", data=data)

@app.route("/hapus_jurnal_penyesuaian/<int:id>")
def hapus_jurnal_penyesuaian(id):
    cursor = db.cursor()

    cursor.execute("DELETE FROM jurnal_penyesuaian WHERE id = %s", (id,))
    db.commit()

    return redirect(url_for("jurnal_penyesuaian_list"))

# =====================
# NERACA SALDO SETELAH PENYESUAIAN
# =====================
@app.route("/neraca_saldo_setelah_penyesuaian")
def neraca_saldo_setelah_penyesuaian():
    cursor = db.cursor(dictionary=True)

    # 1. AMBIL SALDO AWAL
    cursor.execute("SELECT akun, saldo_debit, saldo_kredit FROM saldo_awal")
    rows_saldo = cursor.fetchall()

    saldo_awal_map = {}
    for r in rows_saldo:
        posisi = normal_position(r["akun"])
        debit_sa = float(r["saldo_debit"] or 0)
        kredit_sa = float(r["saldo_kredit"] or 0)

        if posisi == "debit":
            saldo_awal_map[r["akun"]] = debit_sa - kredit_sa
        else:
            saldo_awal_map[r["akun"]] = kredit_sa - debit_sa

    # 2. JURNAL UMUM (bukan penyesuaian)
    cursor.execute("""
        SELECT j.akun, t.tanggal, j.debit, j.kredit
        FROM jurnal j
        JOIN transaksi t ON t.id = j.transaksi_id
        WHERE t.keterangan != 'Penyesuaian'
        ORDER BY t.tanggal, j.id
    """)
    jurnal_umum = cursor.fetchall()

    # 3. JURNAL PENYESUAIAN
    cursor.execute("""
        SELECT jp.akun, t.tanggal, jp.debit, jp.kredit
        FROM jurnal_penyesuaian jp
        JOIN transaksi t ON t.id = jp.transaksi_id
        ORDER BY t.tanggal, jp.id
    """)
    jurnal_penyesuaian = cursor.fetchall()

    # GABUNG SEMUA TRANSAKSI
    semua = jurnal_umum + jurnal_penyesuaian
    semua = sorted(semua, key=lambda x: (x["akun"], x["tanggal"]))

    # 4. HITUNG SALDO AKHIR
    saldo_akhir = {}

    for row in semua:
        akun = row["akun"]
        debit = float(row["debit"] or 0)
        kredit = float(row["kredit"] or 0)
        posisi = normal_position(akun)

        if akun not in saldo_akhir:
            saldo_akhir[akun] = saldo_awal_map.get(akun, 0)

        if posisi == "debit":
            saldo_akhir[akun] = saldo_akhir[akun] + debit - kredit
        else:
            saldo_akhir[akun] = saldo_akhir[akun] + kredit - debit

    # 4B. PENTING! Akun yang ada di saldo awal tapi tidak ada transaksi
    for akun in saldo_awal_map:
        if akun not in saldo_akhir:
            saldo_akhir[akun] = saldo_awal_map[akun]

    # 5. Konversi untuk ditampilkan di tabel
    saldo_list = []
    total_debit = 0
    total_kredit = 0

    for akun, s in saldo_akhir.items():
        posisi = normal_position(akun)

        if posisi == "debit":
            if s >= 0:
                debit = s
                kredit = 0
            else:
                debit = 0
                kredit = abs(s)
        else:
            if s >= 0:
                debit = 0
                kredit = s
            else:
                debit = abs(s)
                kredit = 0

        total_debit += debit
        total_kredit += kredit
        saldo_list.append((akun, debit, kredit))

    return render_template(
        "neraca_saldo_setelah_penyesuaian.html",
        saldo=saldo_list,
        total_debit=total_debit,
        total_kredit=total_kredit
    )

def get_saldo_setelah_penyesuaian():
    cursor = db.cursor(dictionary=True)

    # Ambil saldo awal
    cursor.execute("SELECT akun, saldo_debit, saldo_kredit FROM saldo_awal")
    rows_saldo = cursor.fetchall()

    saldo_awal_map = {}
    for r in rows_saldo:
        posisi = normal_position(r["akun"])
        debit_sa = float(r["saldo_debit"] or 0)
        kredit_sa = float(r["saldo_kredit"] or 0)

        if posisi == "debit":
            saldo_awal_map[r["akun"]] = debit_sa - kredit_sa
        else:
            saldo_awal_map[r["akun"]] = kredit_sa - debit_sa

    # Ambil jurnal umum
    cursor.execute("""
        SELECT j.akun, t.tanggal, j.debit, j.kredit
        FROM jurnal j
        JOIN transaksi t ON t.id = j.transaksi_id
        WHERE t.keterangan != 'Penyesuaian'
    """)
    jurnal_umum = cursor.fetchall()

    # Ambil jurnal penyesuaian
    cursor.execute("""
        SELECT jp.akun, t.tanggal, jp.debit, jp.kredit
        FROM jurnal_penyesuaian jp
        JOIN transaksi t ON t.id = jp.transaksi_id
    """)
    jurnal_penyesuaian = cursor.fetchall()

    semua = jurnal_umum + jurnal_penyesuaian
    semua = sorted(semua, key=lambda x: (x["akun"], x["tanggal"]))

    saldo_akhir = {}

    for row in semua:
        akun = row["akun"]
        debit = float(row["debit"] or 0)
        kredit = float(row["kredit"] or 0)
        posisi = normal_position(akun)

        if akun not in saldo_akhir:
            saldo_akhir[akun] = saldo_awal_map.get(akun, 0)

        if posisi == "debit":
            saldo_akhir[akun] += debit - kredit
        else:
            saldo_akhir[akun] += kredit - debit

    # Format ke (akun, debit, kredit)
    saldo_list = []
    for akun, s in saldo_akhir.items():
        posisi = normal_position(akun)

        if posisi == "debit":
            debit = max(s, 0)
            kredit = max(-s, 0)
        else:
            kredit = max(s, 0)
            debit = max(-s, 0)

        saldo_list.append((akun, debit, kredit))

    return saldo_list

# =====================
# LAPORAN LABA RUGI
# =====================
@app.route("/laba_rugi")
def laba_rugi():
    # --- Panggil ulang perhitungan neraca saldo setelah penyesuaian ---
    saldo_data = get_saldo_setelah_penyesuaian()

    pendapatan = 0
    hpp = 0
    beban_list = []
    total_beban = 0

    for akun, debit, kredit in saldo_data:
        # PENDAPATAN (Penjualan)
        if akun.lower() == "penjualan":
            pendapatan = kredit

        # HPP
        elif akun.upper() == "HPP":
            hpp = debit

        # BEBAN
        elif akun.startswith("Beban"):
            beban_list.append((akun, debit))
            total_beban += debit

    laba_kotor = pendapatan - hpp
    laba_bersih = laba_kotor - total_beban

    return render_template(
        "laba_rugi.html",
        pendapatan=pendapatan,
        hpp=hpp,
        beban_list=beban_list,
        total_beban=total_beban,
        laba_kotor=laba_kotor,
        laba_bersih=laba_bersih
    )

# =====================
# LOGOUT
# =====================
@app.route("/logout")
def logout():
    return redirect(url_for("login"))


# =====================
# RUN SERVER
# =====================
import os

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)

