"""own.py ARG WORKDIR: refreshes MAME loses by itself, with the board's inputs given pass by pass (the board's lost ones left out)"""
import sys,os
a,wd=sys.argv[1:3]; os.environ['MAME_ARGS']=a
sys.argv=['x','run.tap','.',wd,'oq','--ta','25.950','--hi','30000','--words','p6.words','--holds','p6.holds']
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0])
seq=[r for r in range(5600) if r not in HOLD]  # one board refresh per pass
i=0; L=[]
while seq[i]<5500:
    t=m.state[1]; m.step(W.get(seq[i],0))
    if seq[i]>2300 and m.state[1]==t: L.append(seq[i])
    else: i+=1
b=[r for r in sorted(HOLD)]
print(a,'own lost',len(L),'in 4600-4760:',sum(4600<=x<4760 for x in L),'list',L); print('board',len(b),b); m.quit()
