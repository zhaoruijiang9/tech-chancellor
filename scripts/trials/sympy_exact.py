"""Exact public rational matrices/polynomials. Never parse/eval expressions."""
import json,re
from pathlib import Path
import sympy as s

p=json.loads(Path('/input/payload.txt').read_text())
def rational(v):
    if type(v) is int and abs(v)<=1000000:return s.Rational(v)
    if isinstance(v,str) and re.fullmatch(r'-?\d{1,7}(?:/[1-9]\d{0,6})?',v):
        parts=v.split('/');return s.Rational(int(parts[0]),int(parts[1]) if len(parts)==2 else 1)
    raise ValueError('BOUNDED_RATIONAL_REQUIRED')
result={'version':s.__version__}
if 'matrix' in p:
    rows=p['matrix'];n=len(rows)
    if not 1<=n<=8 or any(len(r)!=n for r in rows) or len(p['rhs'])!=n:raise ValueError('MATRIX_BOUND')
    a=s.Matrix([[rational(x) for x in row] for row in rows]);b=s.Matrix([rational(x) for x in p['rhs']])
    det=a.det();result.update(determinant=str(det),rank=a.rank())
    if det:
        solution=a.inv()*b;result.update(solution=[str(x) for x in solution],residual=[str(x) for x in a*solution-b])
    else:result['solution']=None
if 'coefficients' in p:
    values=p['coefficients']
    if not 1<=len(values)<=9:raise ValueError('POLYNOMIAL_BOUND')
    x=s.Symbol('x');expr=sum(rational(c)*x**i for i,c in enumerate(values))
    derivative=s.diff(expr,x);anti=s.integrate(expr,x)
    result['polynomial']={'expression':str(expr),'factorization':str(s.factor(expr)),
        'derivative':str(derivative),'antiderivative':str(anti),'derivative_roundtrip':s.simplify(s.diff(anti,x)-expr)==0,
        'latex':s.latex(expr)}
text=json.dumps(result)
if len(text.encode())>65536:raise ValueError('OUTPUT_BOUND')
Path('/output/result.json').write_text(text)
