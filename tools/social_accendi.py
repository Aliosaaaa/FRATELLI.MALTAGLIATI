#!/usr/bin/env python3
"""
Accende la sincronizzazione automatica di Instagram: trova l'ID dell'account
e collauda il token, prima di metterli nei segreti di GitHub.

PERCHE' ESISTE. Il punto 7 del README ("GET /{page-id}?fields=
instagram_business_account") e' l'unico passaggio davvero scomodo: va fatto
a mano nel Graph API Explorer e si sbaglia facile. Questo script lo fa da se'
partendo dal token di Pagina, e soprattutto COLLAUDA: se il token e' scaduto,
se ha i permessi sbagliati o se il profilo non e' ancora collegato alla Pagina,
lo dici adesso invece di scoprirlo fra sei ore da una Action rossa.

IL TOKEN NON VIENE MAI SCRITTO SU DISCO. Si passa da variabile d'ambiente,
si usa in memoria e finisce li'. Non finisce in un file, non finisce nel repo
(che e' pubblico), non finisce nella cronologia della shell se metti uno
spazio davanti al comando.

USO:
    read -rs IG_TOKEN && export IG_TOKEN        # incolli il token, non si vede
    python3 tools/social_accendi.py

Alla fine stampa i due valori da incollare in
GitHub -> Settings -> Secrets and variables -> Actions.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://graph.facebook.com/v21.0"


def chiama(path, token, **params):
    params["access_token"] = token
    url = f"{API}/{path}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # l'errore di Graph e' JSON e spiega molto meglio del codice HTTP
        try:
            msg = json.load(e)["error"]
        except Exception:
            raise SystemExit(f"❌ Errore HTTP {e.code} su /{path}")
        raise SystemExit(
            f"❌ Graph API dice: {msg.get('message', '?')}\n"
            f"   (tipo {msg.get('type', '?')}, codice {msg.get('code', '?')})\n"
            f"   Di solito significa: token scaduto, permessi mancanti "
            f"(servono instagram_basic, pages_show_list, pages_read_engagement) "
            f"oppure stai usando il token UTENTE invece di quello di PAGINA."
        )


def main():
    token = os.environ.get("IG_TOKEN", "").strip()
    if not token:
        print(__doc__.split("USO:")[1].strip(), file=sys.stderr)
        print("\n❌ IG_TOKEN non impostato.", file=sys.stderr)
        return 1

    print("1/4  Cerco le Pagine Facebook collegate al token…")
    pagine = chiama("me/accounts", token, fields="id,name").get("data", [])
    if not pagine:
        raise SystemExit(
            "❌ Nessuna Pagina.\n"
            "   Vuol dire quasi sempre che questo e' il token UTENTE e non quello\n"
            "   di PAGINA, oppure che all'app mancano i permessi pages_show_list."
        )
    for p in pagine:
        print(f"     · {p['name']}  (id {p['id']})")

    print("\n2/4  Cerco l'account Instagram Business attaccato…")
    trovato = None
    for p in pagine:
        r = chiama(p["id"], token, fields="instagram_business_account{id,username}")
        ig = r.get("instagram_business_account")
        if ig:
            trovato = (p, ig)
            print(f"     ✓ @{ig.get('username', '?')} sulla Pagina «{p['name']}»")
    if not trovato:
        raise SystemExit(
            "❌ Nessuna Pagina ha un account Instagram Business collegato.\n"
            "   Instagram → Impostazioni → Condivisione su altre app → Facebook,\n"
            "   e collega il profilo alla Pagina. Poi rilancia."
        )
    pagina, ig = trovato
    ig_id = ig["id"]

    print("\n3/4  Provo a leggere gli ultimi post…")
    media = chiama(ig_id, token,
                   fields="media.limit(6){id,media_type,timestamp,permalink}")
    posts = media.get("media", {}).get("data", [])
    if not posts:
        raise SystemExit("❌ L'API non restituisce nessun post. Permessi instagram_basic?")
    for m in posts:
        print(f"     · {m.get('timestamp', '?')[:10]}  {m.get('media_type', '?'):10}  "
              f"{m.get('permalink', '')}")

    print("\n4/4  Controllo quanto dura il token…")
    info = chiama("debug_token", token, input_token=token).get("data", {})
    scade = info.get("expires_at", 0)
    if scade == 0:
        print("     ✓ Non scade. È quello giusto (token di Pagina a lunga durata).")
    else:
        import datetime
        quando = datetime.datetime.fromtimestamp(scade)
        print(f"     ⚠️  SCADE il {quando:%d/%m/%Y}. Funziona, ma quel giorno la home\n"
              f"        si ferma di nuovo. Il token di PAGINA derivato da un token\n"
              f"        utente a lunga durata non scade: vedi README_SOCIAL.md punto 6.")

    print("\n" + "─" * 64)
    print("Tutto a posto. Da incollare in GitHub → Settings → Secrets and")
    print("variables → Actions → New repository secret:\n")
    print(f"  IG_USER_ID   {ig_id}")
    print(f"  IG_TOKEN     (il token che hai appena usato)")
    print("\nPoi: Actions → «Sync Instagram» → Run workflow, per il primo giro.")
    print("─" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
