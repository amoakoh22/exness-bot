import sys,re
f,a,b=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
t=open(f).read()
pages=t.split('\f') if '\f' in t else re.split(r'\n\n=== PAGE \d+ ===\n',t)
for i in range(a-1,min(b,len(pages))):
    s=re.sub(r'[ \t]+',' ',pages[i]); s=re.sub(r'\n\s*\n+','\n',s)
    print(f'[p{i+1}]',s.strip())
