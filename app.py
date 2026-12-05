import streamlit as st
import requests, pandas as pd, numpy as np
from datetime import date
from sklearn.cluster import DBSCAN
from urllib.parse import urlencode
import folium
from streamlit_folium import st_folium

API='https://api.inaturalist.org/v1'
st.set_page_config(page_title='Dragonfly Finder UK',page_icon='🪷',layout='wide')
@st.cache_data(ttl=3600)
def get(endpoint, params):
    r=requests.get(API+endpoint,params=params,timeout=30); r.raise_for_status(); return r.json()
@st.cache_data(ttl=86400)
def geocode(q):
    r=requests.get('https://nominatim.openstreetmap.org/search',params={'q':q,'format':'json','countrycodes':'gb','limit':1},headers={'User-Agent':'DragonflyFinderUK/1.0 (personal wildlife research)'},timeout=20); r.raise_for_status(); a=r.json(); return (float(a[0]['lat']),float(a[0]['lon'])) if a else None

def distance(lat,lon,a,b):
    p=np.radians(lat); q=np.radians(a); d=q-p; e=np.radians(b-lon)
    return 6371*2*np.arcsin(np.sqrt(np.clip(np.sin(d/2)**2+np.cos(p)*np.cos(q)*np.sin(e/2)**2,0,1)))

def maps(a,b): return 'https://www.google.com/maps/search/?'+urlencode({'api':1,'query':f'{a:.6f},{b:.6f}'})

st.title('Dragonfly Finder UK')
st.caption('Find repeat sightings, seasonal peaks and photography locations from public iNaturalist records.')
query=st.text_input('Species name','Calopteryx splendens')
try:
    taxa=get('/taxa/autocomplete',{'q':query,'taxon_id':47792,'per_page':15})['results'] if len(query)>2 else []
except Exception as e: st.error(f'Species lookup failed: {e}'); st.stop()
taxa=[t for t in taxa if t.get('rank')=='species']
if not taxa: st.info('Enter a dragonfly or damselfly species name.'); st.stop()
t=st.selectbox('Confirm species',taxa,format_func=lambda t:f"{t.get('preferred_common_name') or t['name']} — {t['name']}")
with st.sidebar:
    st.header('Search settings'); origin=st.text_input('Starting place','Battersea, London'); radius=st.slider('Radius (km)',5,250,50); years=st.slider('Years of records',1,10,5); accuracy=st.slider('Maximum GPS uncertainty (m)',25,500,100); cluster=st.slider('Site clustering distance (m)',100,1000,300); grade=st.checkbox('Research Grade only',True); sort=st.radio('Rank by',['Balanced','Reliability','Distance']); limit=st.slider('Maximum records to retrieve',200,5000,2000,200)
if st.button('Find photography sites',type='primary'):
    st.session_state.pop('result',None)
    try:
        center=geocode(origin)
        if center is None: st.error('Starting place not found.'); st.stop()
        a,b=center; today=date.today(); start=date(today.year-years+1,1,1)
        params={'taxon_id':t['id'],'lat':a,'lng':b,'radius':radius,'d1':start.isoformat(),'d2':today.isoformat(),'geo':'true','per_page':200,'order_by':'observed_on','order':'desc','place_id':6857}
        if grade: params['quality_grade']='research'
        rows=[]; total=0; fetched=0
        with st.spinner('Retrieving observations from iNaturalist…'):
            for page in range(1,(limit+199)//200+1):
                data=get('/observations',{**params,'page':page}); total=data['total_results']; obs=data['results']; fetched+=len(obs)
                for o in obs:
                    if o.get('obscured') or o.get('geoprivacy') in ('obscured','private') or o.get('taxon_geoprivacy') in ('obscured','private'): continue
                    g=o.get('geojson'); acc=o.get('positional_accuracy'); dt=o.get('observed_on'); u=o.get('user') or {}
                    if not g or acc is None or acc>accuracy or not dt or not u.get('id'): continue
                    x,y=g['coordinates']; rows.append(dict(id=o['id'],lat=y,lon=x,day=dt,user=u['id'],accuracy=acc,photo=(o.get('photos') or [{}])[0].get('url'),url=f"https://www.inaturalist.org/observations/{o['id']}"))
                if not obs or fetched>=total: break
        st.session_state.result=(rows,total,fetched,center,t['name'],sort,cluster,years,radius,origin)
    except Exception as e: st.error(f'Live search failed: {e}'); st.stop()
if 'result' not in st.session_state: st.stop()
rows,total,fetched,(a,b),name,sort,cluster,years,radius,origin=st.session_state.result
st.subheader(name); st.caption(f'{origin} · {radius} km · {years} calendar years including current year')
st.write(f'{len(rows)} eligible records from {fetched} retrieved / {total} matching records.')
if fetched<total: st.warning('Search capped: recent records are overrepresented. Increase the record limit or narrow the search.')
if not rows: st.info('No eligible records. Try a wider radius or less restrictive GPS filter.'); st.stop()
df=pd.DataFrame(rows); df['day']=pd.to_datetime(df.day); df['year']=df.day.dt.year; df['month']=df.day.dt.month; df['distance']=distance(a,b,df.lat,df.lon); df=df[df.distance<=radius].copy()
if df.empty: st.info('No records inside radius.'); st.stop()
df['site']=DBSCAN(eps=cluster/1000/6371,min_samples=1,metric='haversine',algorithm='ball_tree').fit_predict(np.radians(df[['lat','lon']]))
unique=df.drop_duplicates(['site','day','user']); monthly=unique.groupby('month').size().reindex(range(1,13),fill_value=0); monthly.index=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']; st.subheader('When to visit'); st.bar_chart(monthly); st.write(f'Peak recorded month: **{monthly.idxmax()}** (observer-days per site; not abundance).')
sites=[]
for k,g in df.groupby('site'):
    lat,lon=g[['lat','lon']].median(); nearest=g.loc[distance(lat,lon,g.lat,g.lon).idxmin()]; lat,lon=nearest.lat,nearest.lon
    n=g.year.nunique(); days=g.day.nunique(); users=g.user.nunique(); age=max(0,(pd.Timestamp(date.today())-g.day.max()).days/365.25); d=float(distance(a,b,lat,lon)); score=30*min(n/years,1)+25*np.exp(-age/2)+20*min(users/5,1)+15*min(days/10,1)+10*max(0,1-g.accuracy.median()/500)
    sites.append(dict(site=int(k),lat=lat,lon=lon,km=d,score=float(score),years=n,days=days,observers=users,records=len(g),latest=g.day.max().date().isoformat()))
s=pd.DataFrame(sites); s['balanced']=s.score-30*s.km/radius; s=s.sort_values({'Balanced':'balanced','Reliability':'score','Distance':'km'}[sort],ascending=sort=='Distance').reset_index(drop=True); s['rank']=s.index+1
st.subheader('Photography sites'); st.caption('Heuristic reliability, not probability of finding a dragonfly. Distances are straight-line. Clusters may merge adjacent habitats. Public access is not verified.')
m=folium.Map(location=[a,b],zoom_start=9); folium.Marker([a,b],tooltip='Starting place',icon=folium.Icon(color='blue')).add_to(m)
for r in s.head(100).itertuples(): folium.Marker([r.lat,r.lon],tooltip=f'Site {r.rank} · {r.score:.0f}/100',popup=folium.Popup(f'<a href="{maps(r.lat,r.lon)}" target="_blank">Google Maps</a>',max_width=250),icon=folium.Icon(color='green')).add_to(m)
st_folium(m,height=480,use_container_width=True,returned_objects=[])
st.dataframe(s[['rank','km','score','years','days','observers','records','latest']].round(1),hide_index=True,use_container_width=True)
for r in s.head(20).itertuples():
    with st.expander(f'Site {r.rank} · {r.km:.1f} km · reliability {r.score:.0f}/100'):
        st.write(f'{r.years} recorded years · {r.days} observation days · {r.observers} observers · latest {r.latest}')
        st.link_button('Open Google Maps',maps(r.lat,r.lon)); st.caption(f'{r.lat:.6f}, {r.lon:.6f} — representative public observation')
        for o in df[df.site==r.site].sort_values('day',ascending=False).head(6).itertuples():
            c1,c2=st.columns([1,3]);
            if o.photo: c1.image(o.photo.replace('square','medium'))
            c2.markdown(f'[{o.day.date()} — original observation]({o.url}) · GPS ±{o.accuracy} m')
s['google_maps']=[maps(r.lat,r.lon) for r in s.itertuples()]; st.download_button('Export all sites (CSV)',s.to_csv(index=False),'dragonfly_sites.csv','text/csv')
st.caption('Data: iNaturalist contributors. Photos link to original records; verify identification yourself. Respect access restrictions and sensitive habitats.')
