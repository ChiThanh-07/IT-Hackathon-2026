"""Choose a single configuration before solving. No scores, filenames or IDs."""
def choose(data):
    pieces=data['pieces']
    vertices=[len(p.get('vertices',())) for p in pieces]
    if sorted(vertices)==[3,8]:return 'R'
    if sum(p['quantity'] for p in pieces)<=8 or not any(vertices):return 'H'
    if len(pieces)>=15 or max(vertices)>=80:return 'R'
    return 'H'
