import os, sqlite3, secrets, requests
from flask import Flask, request, render_template, redirect, url_for, session, flash
from dotenv import load_dotenv
from flask_bcrypt import Bcrypt

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", secrets.token_hex(16))
bcrypt = Bcrypt(app)

INSEE_API_KEY = os.getenv("INSEE_API_KEY", "").strip()
API_SIRENE_URL = "https://api.insee.fr/api-sirene/3.11/siret/{siret}"

PAPPERS_API_KEY = os.getenv("PAPPERS_API_KEY", "").strip()
PAPPERS_PUBLICATIONS_URL = "https://api.pappers.fr/v3/annonces_legales"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "users.db")

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def insee_headers():
    """Entêtes pour l'API Sirene"""
    return {
        "X-INSEE-Api-Key-Integration": INSEE_API_KEY,
        "Accept": "application/json",
    }

def fetch_bodacc_annonces(siren: str, par_page: int = 10, page: int = 1):
    """Interroge l’API Pappers /v3/annonces_legales pour récupérer les annonces BODACC d’un SIREN."""
    if not PAPPERS_API_KEY:
        return [], "Clé API Pappers absente (.env: PAPPERS_API_KEY)"

    params = {
        "api_token": PAPPERS_API_KEY,
        "siren": siren,
        "par_page": par_page,
        "page": page,
    }

    try:
        r = requests.get(PAPPERS_PUBLICATIONS_URL, params=params, timeout=15)
        if r.status_code != 200:
            return [], f"Erreur Pappers {r.status_code} : {r.text[:200]}"

        j = r.json()
        # Nouvelle structure de réponse Pappers v3
        items = j.get("resultats") or j.get("annonces") or []

        annonces = []
        for it in items:
            annonces.append({
                "date": it.get("date_parution"),
                "type": it.get("type_publication"),
                "numero_annonce": it.get("numero_annonce"),
                "bodacc": it.get("bodacc"),
                "tribunal": it.get("tribunal"),
                "ville": it.get("ville"),
                "observations": it.get("objet") or it.get("texte") or it.get("contenu"),
                "lien_pdf": it.get("lien_pdf") or it.get("url_publication"),
            })

        return annonces, None
    except requests.exceptions.RequestException as e:
        return [], f"Erreur de connexion à Pappers : {e}"

@app.route("/")
def index():
    if "user" in session:
        return redirect(url_for("search_company"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Veuillez saisir email et mot de passe.", "danger")
            return redirect(url_for("login"))

        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT password FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        conn.close()

        if row and bcrypt.check_password_hash(row["password"], password):
            session["user"] = email
            flash("Connexion réussie.", "success")
            return redirect(url_for("search_company"))
        else:
            flash("Identifiants invalides.", "danger")
            return redirect(url_for("login"))

    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email et mot de passe requis.", "danger")
            return render_template("register.html")

        hashed_pw = bcrypt.generate_password_hash(password).decode("utf-8")

        conn = get_db()
        cur = conn.cursor()
        try:
            cur.execute(
                "INSERT INTO users (email, phone, password) VALUES (?, ?, ?)",
                (email, phone, hashed_pw)
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            flash("Cet email ou téléphone est déjà utilisé.", "danger")
            return render_template("register.html")

        conn.close()
        session["user"] = email
        return redirect(url_for("search_company"))

    return render_template("register.html")

@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("login"))

@app.route("/dashboard")
def dashboard():
    statut_values = [82, 18]
    return render_template("dashboard.html", statut_values=statut_values)

@app.route("/search", methods=["GET", "POST"])
def search_company():
    if "user" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        siret = request.form.get("siret", "").strip()
        if not siret.isdigit() or len(siret) != 14:
            return render_template("results.html", data=None, error="Numéro SIRET invalide.")

        insee_url = API_SIRENE_URL.format(siret=siret)
        try:
            r = requests.get(insee_url, headers=insee_headers(), timeout=15)
            if r.status_code == 200:
                data = r.json().get("etablissement") or r.json().get("uniteLegale")
                if not data:
                    return render_template("results.html", data=None, error="Aucune donnée trouvée dans la réponse INSEE.")
            elif r.status_code == 404:
                return render_template("results.html", data=None, error="Établissement non trouvé.")
            else:
                return render_template("results.html", data=None, error=f"Erreur API INSEE : {r.status_code}")
        except requests.exceptions.RequestException as e:
            return render_template("results.html", data=None, error=f"Erreur de connexion à INSEE : {e}")

        siren = (
            data.get("siren")
            or (data.get("uniteLegale", {}).get("siren") if isinstance(data.get("uniteLegale"), dict) else None)
        )

        annonces, bodacc_error = ([], None)
        if siren:
            annonces, bodacc_error = fetch_bodacc_annonces(siren)
        else:
            bodacc_error = "SIREN introuvable dans la réponse INSEE."

        return render_template("results.html", data=data, annonces=annonces, bodacc_error=bodacc_error)

    return render_template("search.html")

if __name__ == "__main__":
    app.run(debug=True, port=5500)
