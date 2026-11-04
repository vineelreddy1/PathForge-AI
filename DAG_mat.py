import networkx as nx
import matplotlib.pyplot as plt

# 1. Load your existing GraphML file
G = nx.read_graphml("knowledge_graph.graphml")

# 2. Set layout configuration (planar or shell layout works best for DAGs)
plt.figure(figsize=(12, 10))
pos = nx.shell_layout(G) 

# 3. Draw the architecture components
nx.draw_networkx_nodes(G, pos, node_size=700, node_color='skyblue')
nx.draw_networkx_edges(G, pos, arrowstyle="->", arrowsize=15, edge_color='gray')
nx.draw_networkx_labels(G, pos, font_size=8, font_family="sans-serif")

plt.title("Curriculum Dependency Directed Acyclic Graph (DAG)")
plt.axis("off")

# 4. Save and show the file
plt.savefig("dag_visualization.png", format="PNG", dpi=300)
plt.show()