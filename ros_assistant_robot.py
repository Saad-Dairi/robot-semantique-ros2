import math
import time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rdflib import Graph
from google import genai

# 1. Configuration LLM & Ontologie
client = genai.Client(api_key="VOTRE_CLE_API_ICI")
MODELE = "gemini-3.5-flash-lite"
FICHIER_ONTOLOGIE = "memoire_robot.rdf"

g = Graph()
g.parse(FICHIER_ONTOLOGIE)
print("Mémoire sémantique chargée !")

schema_ontologie = """
Préfixe : PREFIX : <http://mon-robot.org/ontologie#>
          PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
Classes : :Piece, :Objet
Propriété d'objet : :estDans (relie un :Objet à une :Piece)
Propriétés de données : :coordX, :coordY (associées à une :Piece)
Individus connus : :Cles, :Cuisine
"""

# 2. Nœud ROS 2 qui contrôle le robot dans Gazebo
class RobotSemantiqueNode(Node):
    def __init__(self):
        super().__init__('robot_semantique_node')
        self.publisher_ = self.create_publisher(Twist, '/cmd_vel', 10)
        self.subscription = self.create_subscription(Odometry, '/odom', self.odom_callback, 10)
        self.x_actuel = 0.0
        self.y_actuel = 0.0
        self.yaw_actuel = 0.0

    def odom_callback(self, msg):
        # Récupère la position réelle du robot dans Gazebo
        self.x_actuel = msg.pose.pose.position.x
        self.y_actuel = msg.pose.pose.position.y
        q = msg.pose.pose.orientation
        siny_cosp = 2 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1 - 2 * (q.y * q.y + q.z * q.z)
        self.yaw_actuel = math.atan2(siny_cosp, cosy_cosp)

    def aller_vers(self, cible_x, cible_y):
        print(f"[ROS 2] Déplacement en cours vers X={cible_x}, Y={cible_y}...")
        cmd = Twist()
        while rclpy.ok():
            rclpy.spin_once(self, timeout_sec=0.1)
            dx = cible_x - self.x_actuel
            dy = cible_y - self.y_actuel
            distance = math.sqrt(dx**2 + dy**2)

            if distance < 0.15:  # Arrivé à destination !
                cmd.linear.x = 0.0
                cmd.angular.z = 0.0
                self.publisher_.publish(cmd)
                print(f"[ROS 2] Arrivé à destination ({self.x_actuel:.2f}, {self.y_actuel:.2f}) !")
                break

            angle_cible = math.atan2(dy, dx)
            erreur_angle = angle_cible - self.yaw_actuel
            # Normaliser l'angle entre -pi et pi
            erreur_angle = math.atan2(math.sin(erreur_angle), math.cos(erreur_angle))

            if abs(erreur_angle) > 0.2:
                cmd.linear.x = 0.0
                cmd.angular.z = 0.5 if erreur_angle > 0 else -0.5
            else:
                cmd.linear.x = min(0.22, distance)
                cmd.angular.z = 0.5 * erreur_angle

            self.publisher_.publish(cmd)

# 3. Boucle principale combinant LLM + SPARQL + ROS 2
def main():
    rclpy.init()
    robot_node = RobotSemantiqueNode()

    print("\n💬 Discutez avec votre robot ROS 2 ! (Tapez 'quitter' pour arrêter)")
    while rclpy.ok():
        message_humain = input("\n👤 Vous : ")
        if message_humain.lower() in ["quitter", "exit", "stop"]:
            break

        prompt_analyse = f"""
        Tu es le cerveau sémantique d'un robot mobile. Schéma :
        {schema_ontologie}
        Phrase : "{message_humain}"
        
        RÈGLE 1 (Question) : Écris une requête SPARQL SELECT.
        RÈGLE 2 (Information à mémoriser) : Écris une requête SPARQL INSERT DATA (ou DELETE/INSERT).
        RÈGLE 3 (Ordre de déplacement) : Commence par ACTION_NAV suivi d'une requête SPARQL SELECT renvoyant ?x ?y.
        Exemple RÈGLE 3 :
        ACTION_NAV
        PREFIX : <http://mon-robot.org/ontologie#>
        SELECT ?x ?y WHERE {{ :Cles :estDans ?p . ?p :coordX ?x ; :coordY ?y . }}
        
        Renvoie UNIQUEMENT le code SPARQL brut, sans balises markdown.
        """

        try:
            rep = client.models.generate_content(model=MODELE, contents=prompt_analyse)
            requete = rep.text.strip().replace("```sparql", "").replace("```", "").strip()
            print(f"\nSPARQL :\n{requete}")

            if requete.startswith("ACTION_NAV"):
                vraie_req = requete.replace("ACTION_NAV", "").strip()
                res = list(g.query(vraie_req))
                if res:
                    x, y = float(res[0][0]), float(res[0][1])
                    print(f"Robot : J'ai trouvé les coordonnées ({x}, {y}), je démarre !")
                    robot_node.aller_vers(x, y)
                else:
                    print("Robot : Destination introuvable dans mon ontologie.")

            elif "INSERT" in requete.upper() or "DELETE" in requete.upper():
                g.update(requete)
                g.serialize(destination=FICHIER_ONTOLOGIE, format="xml")
                print("Mémoire mise à jour !")
                print("Robot : C'est noté dans mon graphe de connaissances.")

            else:
                res = list(g.query(requete))
                rep_finale = client.models.generate_content(
                    model=MODELE,
                    contents=f'Question: "{message_humain}". Résultat RDF: {res}. Réponds en 1 phrase naturelle en français.'
                )
                print(f"Robot : {rep_finale.text.strip()}")

        except Exception as e:
            print(f"Erreur : {e}")

    robot_node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()