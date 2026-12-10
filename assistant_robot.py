from rdflib import Graph
from google import genai

# 1. Configurer le LLM
client = genai.Client(api_key="VOTRE_CLE_API_ICI")
MODELE = "gemini-3.5-flash-lite"

# 2. Charger l'ontologie créée dans Protégé
FICHIER_ONTOLOGIE = "memoire_robot.rdf"
g = Graph()
g.parse(FICHIER_ONTOLOGIE)
print("Mémoire du robot chargée avec succès !")

schema_ontologie = """
Préfixe de l'ontologie : PREFIX : <http://mon-robot.org/ontologie#>
                         PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
Classes : :Piece, :Objet
Propriété d'objet : :estDans (relie un :Objet à une :Piece)
Propriétés de données : :coordX, :coordY (associées à une :Piece)
Individus déjà présents : :Cles, :Cuisine
"""

def traiter_message(message_humain):
    # Demander au LLM si c'est une QUESTION (SELECT) ou une NOUVELLE INFO (UPDATE)
    prompt_analyse = f"""
    Tu es le cerveau sémantique d'un robot mobile.
    Voici le schéma de ton ontologie :
    {schema_ontologie}

    Analyse la phrase de l'utilisateur : "{message_humain}"
    
    RÈGLE 1 : Si l'utilisateur pose une QUESTION, écris une requête SPARQL SELECT correspondante.
    RÈGLE 2 : Si l'utilisateur donne une INFORMATION à mémoriser, écris une requête SPARQL INSERT DATA (ou DELETE/INSERT) valide.
    RÈGLE 3 : Si l'utilisateur donne un ORDRE DE DÉPLACEMENT (ex: "Va à la cuisine", "Amène-moi les clés"), commence ta réponse par le mot-clé ACTION_NAV suivi d'une requête SPARQL SELECT qui récupère les coordonnées ?x et ?y de la pièce concernée (ou de la pièce où se trouve l'objet demandé).

    RÈGLES STRICTES SPARQL :
    - N'utilise JAMAIS de syntaxe SQL comme LIKE. Utilise directement les noms exacts des individus (ex: :Cuisine, :Cles) sans FILTER inutile.
    - Exemple pour "Va dans la cuisine" :
      ACTION_NAV
      PREFIX : <http://mon-robot.org/ontologie#>
      SELECT ?x ?y WHERE {{ :Cuisine :coordX ?x ; :coordY ?y . }}
    - Exemple pour "Va chercher les clés" :
      ACTION_NAV
      PREFIX : <http://mon-robot.org/ontologie#>
      SELECT ?x ?y WHERE {{ :Cles :estDans ?p . ?p :coordX ?x ; :coordY ?y . }}
    - Si tu utilises rdf:type, déclare toujours PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>.
    - Renvoie UNIQUEMENT le code SPARQL brut (avec ACTION_NAV au début si RÈGLE 3), sans balises markdown.
    """

    reponse_llm = client.models.generate_content(
        model=MODELE,
        contents=prompt_analyse
    )
    requete_sparql = reponse_llm.text.strip().replace("```sparql", "").replace("```", "").strip()
    print(f"\n Requête SPARQL générée :\n{requete_sparql}")
    if requete_sparql.startswith("ACTION_NAV"):
        # Nettoyer le mot-clé ACTION_NAV pour garder uniquement la requête SPARQL
        vraie_requete = requete_sparql.replace("ACTION_NAV", "").strip()
        print(f"\nRequête SPARQL de navigation :\n{vraie_requete}")
        
        resultats = list(g.query(vraie_requete))
        if resultats:
            # Récupérer X et Y (en supposant que la requête renvoie ?x ?y)
            x, y = float(resultats[0][0]), float(resultats[0][1])
            print(f"[ORDRE ROS 2 NAV2] Envoi du robot vers les coordonnées : X={x}, Y={y} !")
            print(f"Robot : C'est compris, je me dirige immédiatement vers ({x}, {y}).")
        else:
            print("Robot : Je ne connais pas les coordonnées de cet endroit ou de cet objet.")
    # Exécuter soit une mise à jour (UPDATE), soit une recherche (SELECT)
    elif "INSERT" in requete_sparql.upper() or "DELETE" in requete_sparql.upper():
        g.update(requete_sparql)
        # Sauvegarder la nouvelle mémoire dans le fichier RDF
        g.serialize(destination=FICHIER_ONTOLOGIE, format="xml")
        print("Ontologie mise à jour et sauvegardée dans memoire_robot.rdf !")
        print("Robot : J'ai bien enregistré cette information dans ma mémoire sémantique.")
    else:
        resultats = list(g.query(requete_sparql))  
        print(f"Résultat brut RDFlib : {resultats}")

        prompt_reponse = f"""
        L'utilisateur a demandé : "{message_humain}"
        Le graphe RDF a retourné ce résultat : {resultats}
        Réponds en une courte phrase naturelle en français en tant que robot assistant.
        """
        reponse_finale = client.models.generate_content(
            model=MODELE,
            contents=prompt_reponse
        )
        print(f"Robot : {reponse_finale.text.strip()}")

# --- BOUCLE DE CONVERSATION EN DIRECT ---
print("\nDiscutez avec le robot ! (Tapez 'quitter' pour arrêter)")
while True:
    texte = input("\nVous : ")
    if texte.lower() in ["quitter", "exit", "stop"]:
        break
    try:
        traiter_message(texte)
    except Exception as e:
        print(f"Erreur lors de l'exécution : {e}")