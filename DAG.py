import networkx as nx
from pyvis.network import Network

# 1. Read your project's DAG file
G = nx.read_graphml("knowledge_graph.graphml")

# 2. Initialize the PyVis interactive network frame
# Setting directed=True forces the visual arrows to render
net = Network(height="800px", width="100%", bgcolor="#222222", font_color="white", directed=True)

# 3. Convert the NetworkX framework data
net.from_nx(G)

# 4. Enable physics simulation so you can drag and drop nodes interactively
net.toggle_physics(True)

# 5. Save and open the dynamic output dashboard
net.show("interactive_dag.html", notebook=False)