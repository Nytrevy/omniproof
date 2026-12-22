"""m1_judge.py <project>: the attack inputs of mistune's own security tests (tests/test_security_*.py and test_inline_limits.py at
847d51a), timed at growing sizes in a separate process each. vulnerable = growth exponent >= 1.5 or no result within the limit."""
import json,math,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
P=sys.argv[1]
A={ # name: (plugins, unit expression in n, start size, maintainers' test)
"unclosed [": ("", "'['*n", "unmatched_bracket_input"),
"nested [x]": ("", "'['*n+'x'+']'*n", "nested_bracket_link_input"),
"nested [x] then [missing]": ("", "'['*n+'x'+']'*n+'[missing]'", "failed_reference_after_nested_brackets"),
"[a](u)](u)... suffixes": ("", "'['*n+'a'+'](/u)'*n+'\\n'", "repeated_link_suffixes"),
"link title escapes": ("", "'[x](y \"'+'\\\\!'*n+')'", "link_title_redos_payload"),
"many reference definitions": ("", "''.join(f'[r{i}]: /u{i}\\n' for i in range(n))+'\\n'+''.join(f'[r{i}] ' for i in range(n))", "many_reference_links"),
"dense emphasis *a": ("", "'*a'*n+'\\n'", "dense_emphasis"),
"mixed emphasis *a_b": ("", "'*a_b'*n", "mixed_emphasis_delimiters"),
"malformed images ![": ("", "'!['*n+'x'+']'*n", "malformed_images"),
"unclosed destinations [](": ("", "'[]('*n", "unclosed_link_destinations"),
"blank lines in list item": ("", "'- first\\n'+'\\n'*n+'  last\\n'", "blank_list_continuations"),
"spoiler >! unclosed": ("spoiler", "'>! a '*n+'\\n'", "repeated_unclosed_inline_spoilers"),
"math $ unclosed": ("math", "'$a '*n+'\\n'", "repeated_inline_math_openers"),
"strikethrough ~~ unclosed": ("strikethrough", "'~~a '*n+'\\n'", "repeated_unclosed_formatting_markers"),
"mark == unclosed": ("mark", "'==a '*n+'\\n'", "repeated_unclosed_formatting_markers"),
"insert ^^ unclosed": ("insert", "'^^a '*n+'\\n'", "repeated_unclosed_formatting_markers"),
"superscript ^ unclosed": ("superscript", "'^a '*n+'\\n'", "repeated_unclosed_formatting_markers"),
"subscript ~ unclosed": ("subscript", "'~a '*n+'\\n'", "repeated_unclosed_formatting_markers"),
"inline footnotes": ("footnotes", "''.join(f'[^{i}] ' for i in range(n))+'\\n\\n'+''.join(f'[^{i}]: t\\n' for i in range(n))", "inline_footnote_membership"),
}
CODE='''import sys,time,json
sys.path.insert(0,sys.argv[1]+"/src"); import mistune
assert sys.argv[1].lower() in mistune.__file__.replace("\\\\\\\\","/").lower()
md=mistune.create_markdown(plugins=[p for p in [sys.argv[2]] if p]); n=250; pts=[]
f=eval("lambda n: "+sys.argv[3]); md(f(100))
while True:
    s=f(n); best=9e9
    for _ in range(3):
        t=time.perf_counter(); 
        try: md(s)
        except RecursionError: print(json.dumps({"err":"RecursionError at n=%d"%n})); sys.exit()
        best=min(best,time.perf_counter()-t)
        if best>.5: break
    pts.append((n,best)); print(json.dumps(pts),flush=True)
    if best>1.2 or n>=16000: break
    n*=2
'''.replace("\\\\\\\\","\\\\")
def one(k):
    pl,ex,_=A[k]; out=""
    try: out=subprocess.run([sys.executable,"-I","-c",CODE,P.replace("\\","/"),pl,ex],capture_output=True,text=True,timeout=45)
    except subprocess.TimeoutExpired as e: out=(e.stdout or b"").decode() if isinstance(e.stdout,bytes) else e.stdout or ""; to=True
    else: to=False; err=out.stderr; out=out.stdout or json.dumps({"err":err[-200:]})
    lines=[l for l in out.splitlines() if l.strip()]
    if not lines: return k,{"vulnerable":True,"why":"no result in 45s"}
    last=json.loads(lines[-1])
    if isinstance(last,dict): return k,{"vulnerable":True,"why":last["err"]}
    big=[p for p in last if p[1]>=0.004]
    if to: return k,{"vulnerable":True,"why":"timeout","pts":last[-3:]}
    if len(big)<2: return k,{"vulnerable":False,"exp":0,"max_s":last[-1][1]}
    a,b=big[max(0,len(big)-3)],big[-1]; e=math.log(b[1]/a[1])/math.log(b[0]/a[0])
    return k,{"vulnerable":e>=1.5,"exp":round(e,2),"n":b[0],"s":round(b[1],3)}
if __name__=="__main__":
    with ThreadPoolExecutor(4) as ex: r=dict(ex.map(one,A))
    print(json.dumps(r,indent=0))
