"""Independent scoring of one behavior selected from previous tests only.

No generated inputs. Only approved source slices and earlier-test traces can be executed.
"""
from pathlib import Path
import importlib.util,json,math,os,sys
def numeric(x):return type(x) in (int,float) and math.isfinite(x)
def integer(x):return type(x) is int
def historical(k,args,old,new):
    """Return supported historical family. Keep incidental differences separate."""
    a=old.get('returns');b=new.get('returns')
    if k=='01-02':
        tile=args[0] if len(args)==1 and type(args[0])==list else args
        if tile==[0,0,0] and all(map(integer,tile)) and a==[0,0,-1] and new=={'returns':None}:
            return 'root parent'
    if k=='01-05' and len(args) in (3,4):
        x,y,z=args[:3]
        if (not (numeric(x) and numeric(y) and integer(z)) or x!=180 or not -85.05112878<=y<=85.05112878 or not 0<=z<=30 or (len(args)==4 and type(args[3]) is not bool)):return None
        if type(a)==type(b)==list and len(a)==len(b)==3 and a[0]==2**z and b[0]==2**z-1 and a[2]==b[2]==z and 0<=b[1]<2**z:
            return 'east edge'
    if k=='02-03' and args in ([[]],[[],None]) and old.get('raises')=='ValueError' and b=={}:
        return 'empty entries'
    if k=='02-09' and len(args)==2 and all(x is None or numeric(x) for x in args) and 0 in args:
        if numeric(a) and numeric(b) and a!=b and b==0:
            return 'zero factor'
    if k=='06-03' and len(args)==2 and type(args[0])==list:
        values,x=args
        if not integer(x) or not all(map(integer,values)) or sorted(values)!=values:return None
        if values.count(x)>1 and b==[values.index(x),len(values)-1-values[::-1].index(x)] and type(a)==list and a!=b:
            return 'duplicate range'
    if k=='06-20' and len(args)==2 and all(map(numeric,args)):
        if all(map(integer,args)):
            if 0 in args and 'returns' in old and new.get('raises')=='ValueError':return 'zero argument'
            if 0 not in args and min(args)<0 and a!=b and b==math.gcd(*args) and numeric(a):return 'signed result'
        if all(type(x) is float for x in args) and 'returns' in old and new.get('raises')=='ValueError':return 'paired noninteger types'
    return None
def exact(k,args):
    anchors={
      '01-02':[[0,0,0]],
      '01-05':[[180.0,-85,1],[180.0,-85,1,False]],
      '02-03':[[[]],[[],None]],
      '02-09':[[0,1],[1,0]],
      '06-03':[[[5,7,7,7,7,8,8,8,8,10],8]],
      '06-20':[[-13,-17],[0,12],[12,0],[0,0],[33.8649,6.12312312]],
    }
    return json.dumps(args,separators=(',',':')) in {json.dumps(item,separators=(',',':')) for item in anchors[k]}
def invoke(path,fn,args):
    name=path.stem
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    try:result=getattr(module,fn)(*args)
    except Exception as e:return {'raises':type(e).__name__}
    return {'returns':json.loads(json.dumps(result,allow_nan=False))}
def main():
    path,fn=sys.argv[1:]
    args=json.load(sys.stdin)
    assert type(args)==list
    assert Path(path).is_file()
    if len(json.dumps(args))>65536:raise ValueError('oversized observation')
    if fn=='parent':
        t=args[0] if len(args)==1 and isinstance(args[0],list) else args
        if len(t)==3 and numeric(t[2]) and abs(t[2])>4096:raise ValueError('unsupported zoom')
    print(json.dumps(invoke(Path(path),fn,args),allow_nan=False))
if __name__=='__main__':main()
