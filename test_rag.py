import time
import requests
#test_rag.py pose une série de questions à l'API MaintiDoc et génère le rapport de tests docs/rapport_tests.md. Le verdict (OK / Partiel / Faux) est rempli à la main après lecture des réponses.

API_URL = "http://localhost:8000"

# (catégorie, question, page attendue ou None)
TESTS = [
    ("Texte", "Qu'est-ce que le MTBF ?", 2),
    ("Texte", "Que signifie MTTR ?", 3),
    ("Texte", "Quelle est la différence entre maintenance corrective et préventive ?", 4),
    ("Texte", "Quels sont les 5 niveaux de maintenance ?", 3),
    ("Texte", "Quelle teneur maximale en eau admet-on dans l'huile moteur ?", 6),
    ("Texte", "Tous les combien d'heures visite-t-on les injecteurs ?", 13),
    ("Figure", "Que montre la figure 17 ?", 11),
    ("Figure", "Que montre la figure 22 ?", 13),
    ("Image", "Montre-moi une image de pompe à combustible", 13),
    ("Absent", "Quel est le prix d'un moteur Diesel MAN ?", None),
    ("Absent", "Comment réparer une turbine à gaz ?", None),
    ("Suivi", "Et le MTBO ?", 3),
]

def main():
    lignes = []
    for i, (cat, question, attendue) in enumerate(TESTS, start=1):
        debut = time.time()
        try:
            r = requests.post(f"{API_URL}/ask", json={"question": question, "history": []}, timeout=300)
            data = r.json()
            reponse = data["answer"].replace("\n", " ")
            pages = data["pages"]
        except Exception as e:
            reponse, pages = f"ERREUR : {e}", []
        duree = round(time.time() - debut, 1)
        page_ok = "oui" if attendue and attendue in pages else ("n/a" if attendue is None else "non")
        print(f"[{i}/{len(TESTS)}] {question} ({duree} s)")
        lignes.append(
            f"| {i} | {cat} | {question} | {attendue or '-'} | {pages} | {page_ok} | {duree} | {reponse[:300]} | À COMPLÉTER |"
        )

    entete = (
        "# Rapport de tests documentaires (L1.6)\n\n"
        "Verdict : OK (réponse exacte et sourcée), Partiel, Faux. À remplir après lecture du PDF.\n\n"
        "| N° | Catégorie | Question | Page attendue | Pages renvoyées | Page attendue trouvée | Durée (s) | Réponse (début) | Verdict |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
    )
    with open("docs/rapport_tests.md", "w", encoding="utf-8") as f:
        f.write(entete + "\n".join(lignes) + "\n")
    print("Rapport écrit dans docs/rapport_tests.md")

if __name__ == "__main__":
    main()