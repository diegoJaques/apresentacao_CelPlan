import laspy,numpy as np,rasterio,sys,glob,os,json
from rasterio.transform import from_origin
from scipy.interpolate import griddata
from scipy import ndimage as ndi
def fill_nearest(a):
    m=np.isnan(a)
    if not m.any():return a
    i=ndi.distance_transform_edt(m,return_distances=False,return_indices=True)
    return a[tuple(i)]
for f in sorted(glob.glob('laz_*.laz')):
    k=f[4:-4];o=f'r1m/{k}.tif'
    if os.path.exists(o):continue
    l=laspy.read(f);x=np.asarray(l.x);y=np.asarray(l.y);z=np.asarray(l.z);c=np.asarray(l.classification)
    r=np.asarray(l.red)>>8;g=np.asarray(l.green)>>8;b=np.asarray(l.blue)>>8
    x0,x1=np.ceil(np.percentile(x,0.5)),np.floor(np.percentile(x,99.5));y0,y1=np.ceil(np.percentile(y,0.5)),np.floor(np.percentile(y,99.5))
    W,H=int(x1-x0),int(y1-y0)
    m=(x>=x0)&(x<x1)&(y>y0)&(y<=y1);x,y,z,c,r,g,b=[v[m] for v in (x,y,z,c,r,g,b)]
    col=((x-x0)).astype(int);row=((y1-y)).astype(int);cell=row*W+col
    # DSM = max z; class & rgb of top point
    order=np.lexsort((z,cell));cs=cell[order];last=np.r_[cs[1:]!=cs[:-1],True]
    top=order[last];dsm=np.full(H*W,np.nan);dsm[cell[top]]=z[top]
    cls=np.zeros(H*W,'uint8');cls[cell[top]]=c[top]
    rgb=np.zeros((3,H*W),'float32')
    cnt=np.bincount(cell,minlength=H*W)
    for i,v in enumerate((r,g,b)):rgb[i]=np.bincount(cell,weights=v,minlength=H*W)/np.maximum(cnt,1)
    # DTM: min ground z
    gm=c==2;gz=np.full(H*W,np.inf);np.minimum.at(gz,cell[gm],z[gm]);gz[np.isinf(gz)]=np.nan
    gz=gz.reshape(H,W);rr,cc=np.nonzero(~np.isnan(gz))
    # interpolação linear em grade 4 m para velocidade, depois bilinear
    s=4;gs=np.full((H//s+1,W//s+1),np.nan)
    tmp=np.full(gs.shape,np.inf);np.minimum.at(tmp,(rr//s,cc//s),gz[rr,cc]);gs=np.where(np.isinf(tmp),np.nan,tmp)
    pr,pc=np.nonzero(~np.isnan(gs));GR,GC=np.mgrid[0:gs.shape[0],0:gs.shape[1]]
    gi=griddata((pr,pc),gs[pr,pc],(GR,GC),method='linear');gi=fill_nearest(gi)
    dtm=ndi.zoom(gi,s,order=1)[:H,:W]
    dtm=np.where(np.isnan(gz),dtm,np.minimum(gz,dtm+0.5))
    dsm=fill_nearest(dsm.reshape(H,W))
    ndsm=np.clip(dsm-dtm,0,None).astype('float32')
    cls=cls.reshape(H,W);cls[cnt.reshape(H,W)==0]=0
    with rasterio.open(o,'w',driver='GTiff',width=W,height=H,count=6,dtype='float32',crs='EPSG:31983',transform=from_origin(x0,y1,1,1),compress='deflate') as d:
        d.write(np.stack([ndsm,cls.astype('float32'),rgb[0].reshape(H,W),rgb[1].reshape(H,W),rgb[2].reshape(H,W),dtm.astype('float32')]))
        d.descriptions=('ndsm','classe_lidar','R','G','B','dtm')
    print(k,W,H,'ndsm p50/p95/max',np.percentile(ndsm,[50,95]).round(1),ndsm.max().round(1),'classes',np.unique(cls,return_counts=True)[0])
