from base import *
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
def clean(v):
    s=str(v).strip()
    return '' if s.lower() in ('','na','nan','null','none') else s
def avg(vals):return float(np.mean(vals)) if vals else None
def rounded(vals):return [None if v is None else round(v,6) for v in vals]
def chart(a):
    s=load(a.chart_spec);typ=s.get('chart_type','grouped_bar')
    cols,rows,_=table(a.data,s.get('sheet'),False)
    x=seq(s,'x_col','x');y=seq(s,'y_col','y');g=seq(s,'group_col','group','hue') or None;e=seq(s,'err_col','yerr','error_col') or None
    if not x or not y or any(k and k not in cols for k in (x,y,g,e)) or (typ=='heatmap' and not g):
        raise ValueError('Need x,y and valid columns (group required for heatmap). Available '+str(cols))
    def group(r):return clean(r.get(g)) if g else s.get('series_label',y)
    X=list(dict.fromkeys(clean(r.get(x)) for r in rows if clean(r.get(x))))
    G=list(dict.fromkeys(group(r) for r in rows if group(r)))
    if not X or not G:raise ValueError('Empty axes')
    vals=defaultdict(list);errs=defaultdict(list);dots=defaultdict(list)
    for r in rows:
        k=clean(r.get(x));z=group(r);v=number(r.get(y));u=number(r.get(e))
        if not k or not z or v is None:continue
        vals[z,k].append(v)
        if u is not None:errs[z,k].append(u)
        if number(k)!=None:dots[z].append([number(k),v])
    family=[k.strip() for k in a.font_family.split(',')] if a.font_family else s.get('font_sans',['DejaVu Sans'])
    mpl.rcParams.update({'svg.fonttype':'none','pdf.fonttype':42,'ps.fonttype':42,'axes.unicode_minus':False,'font.sans-serif':[family] if isinstance(family,str) else family})
    fig,ax=plt.subplots(figsize=((a.width_mm or s.get('width_mm',174))/25.4,s.get('height_mm',105)/25.4),layout='constrained')
    def title(key,col):
        u=s.get(key+'_unit','')
        return s.get(key+'_label',col)+(' ('+u+')' if u else '')
    xl=title('x',x);yl=title('y',y)
    series=[];bottom=np.zeros(len(X));idx=np.arange(len(X));step=min(.75/len(G),.36)
    numeric_line=typ=='line' and all(number(k)!=None for k in X)
    colors='0072B2 E69F00 009E73 D55E00 CC79A7 56B4E9 333333 882255'.split()
    for i,z in enumerate(G):
        c=s.get('color_map',{}).get(z,'#'+colors[i%8]);m='os^DvPX*'[i%8]
        data=[vals[z,k] for k in X];means=list(map(avg,data));errors=[];definitions=[]
        for k,l in zip(X,data):
            u=avg(errs[z,k]);kind=e if u!=None else None
            if u is None and len(l)>1:u=float(np.std(l,ddof=1));kind='sample SD'
            errors.append(u);definitions.append(kind)
        arr=np.array(means,dtype=float);ye=None if all(v is None for v in errors) else [v or 0 for v in errors]
        item=dict(name=z,color=c,marker=m,n=sum(map(len,data)),x_values=X,y_means=rounded(means),observations=data)
        if typ in ('bar','grouped_bar','line'):
            kinds=list(dict.fromkeys(u for u in definitions if u))
            item.update(y_errors=rounded(errors),error_sources=definitions,error_definition=kinds[0] if len(kinds)==1 else 'mixed' if kinds else None)
            if typ=='line':ax.errorbar(list(map(float,X)) if numeric_line else idx,arr,yerr=ye,label=z,color=c,marker=m,lw=1.8,ms=5.5,capsize=3)
            else:ax.bar(idx+(i-(len(G)-1)/2)*step,arr,step*.92,yerr=ye,capsize=3,label=z,color=c)
        elif typ=='stacked_bar':
            heights=np.nan_to_num(arr);ax.bar(idx,heights,.58,bottom=bottom.copy(),label=z,color=c);bottom+=heights
        elif typ=='scatter':
            pts=dots[z];item=dict(name=z,n=len(pts),points=pts,marker=m,color=c)
            ax.scatter([u for u,v in pts],[v for u,v in pts],s=38,alpha=.88,label=z,color=c,marker=m)
        elif typ=='box':item['medians']=[float(np.median(l)) if l else None for l in data]
        elif typ=='heatmap':item=dict(name=z,n=item['n'],x_values=X,values=[round(v,4) if v!=None else None for v in means])
        else:raise ValueError('Unsupported chart_type '+str(typ))
        series.append(item)
    if typ=='box':
        rng=np.random.default_rng(42);labels=[]
        for k in X:
            for z,it in zip(G,series):
                l=vals[z,k]
                if not l:continue
                labels.append(k+('\n'+z if g else ''));p=len(labels)
                ax.boxplot(l,positions=[p],widths=.52,patch_artist=True,showfliers=False,boxprops=dict(facecolor=it['color'],alpha=.55),medianprops=dict(color='black'))
                ax.scatter(p+rng.uniform(-.14,.14,len(l)),l,color=it['color'],s=17,zorder=3)
        ax.set_xticks(range(1,len(labels)+1),labels)
    elif typ=='heatmap':
        mat=np.array([[avg(vals[z,k]) for k in X] for z in G],dtype=float)
        cmap=s.get('cmap','coolwarm' if np.any(mat<0) and np.any(mat>0) else 'viridis')
        im=ax.imshow(mat,aspect='auto',cmap=cmap,interpolation='nearest')
        fig.colorbar(im,ax=ax,label=yl);yl=g
        ax.set_yticks(range(len(G)),G);ax.set_xticks(idx,X)
        for (i,j),v in np.ndenumerate(mat):
            if np.isfinite(v):
                rgb=im.cmap(im.norm(v))[:3]
                ax.text(j,i,f'{v:.2f}',ha='center',va='center',color='white' if np.dot(rgb,[.299,.587,.114])<.52 else 'black')
    elif typ!='scatter' and not numeric_line:ax.set_xticks(idx,X)
    if typ!='heatmap':
        ax.spines[['right','top']].set_visible(False);ax.set_axisbelow(True);ax.grid(axis='y',ls='--',alpha=.28)
    show=typ not in ('heatmap','box') and (len(G)>1 or s.get('show_legend',True))
    if show:ax.legend(title=s.get('legend_title'),loc=s.get('legend_loc','best'),frameon=False,fontsize=8.5)
    ax.tick_params(labelsize=8.5);ax.set_xlabel(xl,fontsize=9.5);ax.set_ylabel(yl,fontsize=9.5)
    ax.set_title(s.get('title',''),fontsize=11)
    if s.get('y_lim'):ax.set_ylim(*s['y_lim'])
    if s.get('panel_label'):fig.text(.01,.98,s['panel_label'],va='top',fontsize=13,fontweight='bold',gid='figure-panel-label')
    Path(a.out_prefix).parent.mkdir(parents=True,exist_ok=True)
    outputs={'dpi':a.dpi}
    for ext in ['svg','pdf','png']:
        file=a.out_prefix+'.'+ext;fig.savefig(file,dpi=a.dpi);outputs[ext]=file
        if ext=='svg' and s.get('panel_label'):
            doc=tree(file)
            for n in doc.xpath('//*[@id="figure-panel-label"]'):
                if tag(n)=='g':
                    n.set('id','panel-holder');next(n.iter('{'+SVG+'}text')).set('id','figure-panel-label')
            save(file,xml(doc))
    plt.close(fig)
    report=dict(schema_version=V,source_data=a.data,sheet=s.get('sheet'),row_count=len(rows),chart_type=typ,axes=dict(x=x,y=y,group=g,error=e,x_label=xl,y_label=yl,x_unit=s.get('x_unit'),y_unit=s.get('y_unit')),series_count=len(G),series=series,outputs=outputs,legend_visible=show,legend_bijection_verified=bool(show and all(it['n'] for it in series)))
    if typ=='heatmap':report.update(cmap=cmap,editability='matrix may be raster, labels are text')
    save(a.out_mapping,report);return report,0
