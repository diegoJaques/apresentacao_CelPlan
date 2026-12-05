import json,glob,numpy as np,rasterio,csv
S=json.load(open('sites.json'));R=5
def agg(a,k=R):
    H,W=a.shape;H2,W2=H//k*k,W//k*k;return a[:H2,:W2].reshape(H2//k,k,W2//k,k).mean(axis=(1,3))
def aggm(a,m,k=R):
    s=agg(np.where(m,a,0),k);n=agg(m.astype(float),k);return np.where(n>0,s/np.maximum(n,1e-9),np.nan)
def met(p,r):
    m=~(np.isnan(p)|np.isnan(r));p,r=p[m],r[m]
    if len(p)<20:return dict(n=int(len(p)),mae=np.nan,rmse=np.nan,vies=np.nan,r2=np.nan)
    e=p-r;return dict(n=int(len(p)),mae=float(np.abs(e).mean()),rmse=float(np.sqrt((e**2).mean())),vies=float(e.mean()),r2=float(1-((e**2).sum()/((r-r.mean())**2).sum())))
# DA: global calibration (1 reta para todas as quadrículas) — uso realista; por quadrícula = teto otimista
D={}
for s in S.values():
    for t in s['tiles']:
        k=t[:-4];a=rasterio.open(f'r1m/{k}.tif').read();P=np.load(f'r1m/{k}_produtos.npz');da=np.load(f'r1m/{k}_da.npy')
        D[k]=dict(ndsm=a[0],cls=a[1],obh=np.nan_to_num(P['obh']),obp=np.nan_to_num(P['obp']),chm=np.nan_to_num(P['chm']),da=da)
X=np.concatenate([v['da'][::7,::7].ravel() for v in D.values()]);Y=np.concatenate([v['ndsm'][::7,::7].ravel() for v in D.values()])
ga,gb=np.polyfit(X,Y,1)
rows=[];bins=[(0,10),(10,30),(30,60),(60,200)];brow=[]
for site,s in S.items():
    acc={}
    for t in s['tiles']:
        v=D[t[:-4]];nd=v['ndsm'];b=(v['cls']==6)&(nd>2.5);g=(v['cls']==5)&(nd>1.5)
        a,c=np.polyfit(v['da'].ravel(),nd.ravel(),1)
        comb=np.where(v['obp']>0.5,v['obh'],v['chm'])
        L=dict(ref=agg(nd),fb=agg(b.astype(float)),fv=agg(g.astype(float)),ref_b=aggm(nd,b),ob_b=aggm(v['obh'],b),ref_g=aggm(nd,g),chm_g=aggm(v['chm'],g),
               comb=agg(comb),da_t=agg(a*v['da']+c),da_g=agg(ga*v['da']+gb),obp=agg(v['obp']))
        for k2,x in L.items():acc.setdefault(k2,[]).append(x.ravel())
    A={k2:np.concatenate(x) for k2,x in acc.items()}
    bm=A['fb']>=0.6;vm=A['fv']>=0.6
    det_ref=A['fb']>=0.5;det_ob=A['obp']>=0.5
    tp=(det_ref&det_ob).sum();prec=tp/max(det_ob.sum(),1);rec=tp/max(det_ref.sum(),1)
    r=dict(ambiente=site,celulas_5m=len(A['ref']),pct_predio=round(100*bm.mean(),1),pct_vegetacao=round(100*vm.mean(),1),
           altura_media_lidar=round(float(np.nanmean(A['ref'])),1),altura_p95_lidar=round(float(np.nanpercentile(A['ref'],95)),1))
    for name,(p,rr,m) in {'predio_google':(A['ob_b'],A['ref_b'],bm),'veg_meta':(A['chm_g'],A['ref_g'],vm),'tudo_combinado':(A['comb'],A['ref'],np.ones_like(bm)),'tudo_depthanything_cal_global':(A['da_g'],A['ref'],np.ones_like(bm)),'tudo_depthanything_cal_quadricula':(A['da_t'],A['ref'],np.ones_like(bm))}.items():
        q=met(p[m],rr[m]);r[name+'_mae']=round(q['mae'],2);r[name+'_vies']=round(q['vies'],2);r[name+'_r2']=round(q['r2'],2)
    r['deteccao_predio_precisao']=round(prec,2);r['deteccao_predio_recall']=round(rec,2)
    rows.append(r)
    for lo,hi in bins:
        m=bm&(A['ref_b']>=lo)&(A['ref_b']<hi);q=met(A['ob_b'][m],A['ref_b'][m])
        brow.append(dict(ambiente=site,faixa=f'{lo}-{hi} m',n=q['n'],mae=round(q['mae'],1),vies=round(q['vies'],1)))
# total
with open('resultado_ambientes.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with open('resultado_faixas_predio.csv','w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(brow[0]));w.writeheader();w.writerows(brow)
import pandas as pd
pd.set_option('display.width',250);pd.set_option('display.max_columns',40)
df=pd.DataFrame(rows).set_index('ambiente');print(df.T.to_string())
bf=pd.DataFrame(brow);print(bf[bf.n>=20].to_string())
print('DA global fit',ga,gb)
