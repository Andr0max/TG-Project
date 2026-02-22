import torch
import torch.nn.functional as F
from torch_geometric.nn import GCNConv
from torch_geometric.data import Data
from neo4j import GraphDatabase
from sklearn.preprocessing import LabelEncoder
import numpy as np

# --- 1. CONFIGURATION NEO4J ---
URI = "bolt://localhost:7687"
AUTH = ("neo4j", "12345678") # <-- Verifier Mot de Passe

print("1. Connexion à Neo4j...")
driver = GraphDatabase.driver(URI, auth=AUTH)

# --- 2. RECUPERATION DES DONNEES ---
def get_data():
    with driver.session() as session:
        # Jbed les Noeuds (Nodes)
        print("   - Récupération des étudiants et cours...")
        nodes_res = session.run("""
            MATCH (n) WHERE n:Student OR n:Course 
            RETURN n.id as id, labels(n)[0] as type, coalesce(n.level, 'Unknown') as level
        """)
        nodes = [r.data() for r in nodes_res]
        
        # Jbed les Liens (Edges)
        print("   - Récupération des relations...")
        edges_res = session.run("""
            MATCH (s:Student)-[:VALIDATED]->(c:Course) RETURN s.id as src, c.id as dst
            UNION
            MATCH (c1:Course)-[:REQUIRES]->(c2:Course) RETURN c1.id as src, c2.id as dst
        """)
        edges = [(r["src"], r["dst"]) for r in edges_res]
        
    return nodes, edges

try:
    node_list, edge_list = get_data()
    print(f"   > Trouvé: {len(node_list)} noeuds et {len(edge_list)} relations.")
except Exception as e:
    print(f"❌ ERREUR NEO4J: {e}")
    exit()

# --- 3. PREPARATION POUR GNN ---
print("2. Préparation du Graphe pour PyTorch...")

# Encoder les IDs (S001 -> 0, CS101 -> 1...)
node_ids = [n['id'] for n in node_list]
encoder = LabelEncoder()
encoder.fit(node_ids)
node_mapping = dict(zip(node_ids, range(len(node_ids))))

# Encoder les Features (Level L1..M2 -> Chiffres)
level_map = {'L1': 1, 'L2': 2, 'L3': 3, 'M1': 4, 'M2': 5, 'Unknown': 0}

x_features = []
for n in node_list:
    lvl_val = level_map.get(n['level'], 0)
    type_val = 1 if n['type'] == 'Student' else 0 # 1 si Etudiant, 0 si Cours
    x_features.append([lvl_val, type_val])

x = torch.tensor(x_features, dtype=torch.float)

# Construire les relations (Edge Index)
edge_idx = []
for src, dst in edge_list:
    if src in node_mapping and dst in node_mapping:
        edge_idx.append([node_mapping[src], node_mapping[dst]])

if len(edge_idx) == 0:
    print("❌ ERREUR: Aucune relation trouvée ! Vérifie si la base est vide.")
    exit()

edge_index = torch.tensor(edge_idx, dtype=torch.long).t().contiguous()

# Créer l'objet Data GNN
data = Data(x=x, edge_index=edge_index)

# --- 4. LE MODELE (GCN) ---
class GNNModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = GCNConv(2, 16) # 2 features en entrée
        self.conv2 = GCNConv(16, 16)
        self.classifier = torch.nn.Linear(32, 1) # 16+16 = 32 (concat)

    def forward(self, x, edge_index, src_idx, dst_idx):
        # Etape 1: Message Passing (Graphe)
        h = self.conv1(x, edge_index).relu()
        h = self.conv2(h, edge_index)
        
        # Etape 2: Prédiction de lien (Link Prediction)
        # On prend l'embedding du noeud Source et du noeud Destination
        node_src = h[src_idx]
        node_dst = h[dst_idx]
        
        # On les colle ensemble
        cat = torch.cat([node_src, node_dst], dim=-1)
        return torch.sigmoid(self.classifier(cat))

# --- 5. ENTRAINEMENT ---
print("3. Démarrage de l'entraînement...")
model = GNNModel()
optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
criterion = torch.nn.BCELoss()

# On prépare les données d'entrainement (Tous les liens existants = Label 1)
src_train = data.edge_index[0]
dst_train = data.edge_index[1]
labels = torch.ones(len(src_train))

for epoch in range(101):
    optimizer.zero_grad()
    pred = model(data.x, data.edge_index, src_train, dst_train)
    loss = criterion(pred.squeeze(), labels)
    loss.backward()
    optimizer.step()
    
    if epoch % 20 == 0:
        print(f"   Epoch {epoch} | Loss: {loss.item():.4f}")

# --- 6. TEST DE PREDICTION ---
print("\n4. Test de Recommandation (S001 -> Big Data ?)")
student = "S001"
course = "M102" # Big Data

if student in node_mapping and course in node_mapping:
    u = torch.tensor([node_mapping[student]])
    v = torch.tensor([node_mapping[course]])
    
    with torch.no_grad():
        score = model(data.x, data.edge_index, u, v).item()
    
    print(f"   Etudiant: {student}")
    print(f"   Cours: {course}")
    print(f"   Score GNN: {score:.4f}  ({score*100:.1f}%)")
    
    if score > 0.5:
        print("   ✅ RECOMMANDATION : OUI")
    else:
        print("   ❌ RECOMMANDATION : NON (Pas encore prêt)")
else:
    print("   Erreur: ID introuvable dans le graphe.")