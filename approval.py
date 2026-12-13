import hmac, hashlib, os
#approval.py crée et vérifie le jeton d'approbation d'un ticket. Le jeton dépend de l'utilisateur et du contenu exact : si le contenu change, le jeton devient invalide.

SECRET = os.getenv("APPROVAL_SECRET", "secret-de-demo-a-changer")

def make_token(user, equipment_id, title, description):
    contenu = f"{user}|{equipment_id}|{title}|{description}"
    sig = hmac.new(SECRET.encode(), contenu.encode(), hashlib.sha256).hexdigest()
    return f"{user}:{sig}"

def check_token(token, equipment_id, title, description):
    # Renvoie l'utilisateur si le jeton est valide, sinon None
    try:
        user, sig = token.split(":", 1)
    except ValueError:
        return None
    attendu = make_token(user, equipment_id, title, description).split(":", 1)[1]
    return user if hmac.compare_digest(sig, attendu) else None