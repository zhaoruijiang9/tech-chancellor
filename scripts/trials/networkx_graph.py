"""Public directed edge list -> bounded graph analysis; no file/network I/O."""
import json, math
from pathlib import Path
import networkx as nx

p=json.loads(Path('/input/payload.txt').read_text())
nodes=p.get('nodes',[]);edges=p['edges']
def label(v):
    if not isinstance(v,str) or not 1<=len(v)<=80:raise ValueError('NODE_LABEL')
    return v
if not isinstance(nodes,list) or len(nodes)>200 or not isinstance(edges,list) or len(edges)>1000:raise ValueError('GRAPH_BOUND')
g=nx.DiGraph();g.add_nodes_from(label(n) for n in nodes)
for e in edges:
    w=e.get('weight',1)
    if type(w) not in (int,float) or not math.isfinite(w) or not 0<=w<=1000000:raise ValueError('NONNEGATIVE_WEIGHT')
    g.add_edge(label(e['source']),label(e['target']),weight=w)
if len(g)>200:raise ValueError('NODE_BOUND')
dag=nx.is_directed_acyclic_graph(g)
result={'version':nx.__version__,'nodes':len(g),'edges':g.number_of_edges(),'is_dag':dag,
        'topological_order':list(nx.topological_sort(g)) if dag else None,
        'strong_components':[sorted(c) for c in nx.strongly_connected_components(g)],
        'cycle_witness':nx.find_cycle(g) if not dag else []}
if 'source' in p and 'target' in p:
    s,t=label(p['source']),label(p['target'])
    result['reachable']=nx.has_path(g,s,t)
    if result['reachable']:
        result['shortest_path']=nx.shortest_path(g,s,t,weight='weight')
        result['distance']=nx.shortest_path_length(g,s,t,weight='weight')
if 'impact_node' in p:result['downstream_nodes']=sorted(nx.descendants(g,label(p['impact_node'])))
text=json.dumps(result,ensure_ascii=False)
if len(text.encode())>65536:raise ValueError('OUTPUT_BOUND')
Path('/output/result.json').write_text(text)
