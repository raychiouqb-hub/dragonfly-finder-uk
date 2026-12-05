import streamlit as st
from streamlit_js_eval import get_geolocation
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
# Curated starter catalogue; additional species available via name search.
CATALOGUE = {
'Demoiselles': [('Banded Demoiselle','Calopteryx splendens'),('Beautiful Demoiselle','Calopteryx virgo')],
'Emerald damselflies': [('Emerald Damselfly','Lestes sponsa'),('Scarce Emerald Damselfly','Lestes dryas'),('Willow Emerald Damselfly','Chalcolestes viridis')],
'Other damselflies': [('Large Red Damselfly','Pyrrhosoma nymphula'),('Small Red Damselfly','Ceriagrion tenellum'),('Azure Damselfly','Coenagrion puella'),('Common Blue Damselfly','Enallagma cyathigerum'),('Blue-tailed Damselfly','Ischnura elegans'),('Scarce Blue-tailed Damselfly','Ischnura pumilio'),('Red-eyed Damselfly','Erythromma najas'),('Small Red-eyed Damselfly','Erythromma viridulum'),('Variable Damselfly','Coenagrion pulchellum'),('White-legged Damselfly','Platycnemis pennipes'),('Southern Damselfly','Coenagrion mercuriale'),('Northern Damselfly','Coenagrion hastulatum')],
'Hawkers': [('Emperor Dragonfly','Anax imperator'),('Lesser Emperor','Anax parthenope'),('Southern Hawker','Aeshna cyanea'),('Brown Hawker','Aeshna grandis'),('Migrant Hawker','Aeshna mixta'),('Common Hawker','Aeshna juncea'),('Norfolk Hawker','Aeshna isoceles'),('Hairy Dragonfly','Brachytron pratense'),('Southern Migrant Hawker','Aeshna affinis')],
'Clubtails and golden-rings': [('Common Clubtail','Gomphus vulgatissimus'),('Golden-ringed Dragonfly','Cordulegaster boltonii')],
'Emerald dragonflies': [('Downy Emerald','Cordulia aenea'),('Brilliant Emerald','Somatochlora metallica'),('Northern Emerald','Somatochlora arctica')],
'Chasers and skimmers': [('Broad-bodied Chaser','Libellula depressa'),('Four-spotted Chaser','Libellula quadrimaculata'),('Scarce Chaser','Libellula fulva'),('Black-tailed Skimmer','Orthetrum cancellatum'),('Keeled Skimmer','Orthetrum coerulescens')],
'Darters': [('Common Darter','Sympetrum striolatum'),('Ruddy Darter','Sympetrum sanguineum'),('Black Darter','Sympetrum danae'),('Yellow-winged Darter','Sympetrum flaveolum'),('Red-veined Darter','Sympetrum fonscolombii'),('White-faced Darter','Leucorrhinia dubia')]
}
@st.cache_data(ttl=86400)
def lookup_species(name):
    results=get('/taxa/autocomplete',{'q':name,'taxon_id':47792,'per_page':15})['results']
    return next((x for x in results if x.get('rank')=='species' and x.get('name','').lower()==name.lower()),None)

t=st.session_state.get('selected_taxon')
if not t:
    st.subheader('1. Choose your species')
    mode=st.radio('Selection method',['Browse photographs','Search by name'],horizontal=True)
    if mode=='Browse photographs':
        group=st.selectbox('Species group',list(CATALOGUE))
        for common,scientific in CATALOGUE[group]:
            try: taxon=lookup_species(scientific)
            except requests.RequestException: taxon=None
            c1,c2=st.columns([1,3])
            photo=(taxon or {}).get('default_photo') or {}
            if photo.get('medium_url') or photo.get('square_url'):
                c1.image(photo.get('medium_url') or photo.get('square_url'),width=100)
                if photo.get('attribution'): c1.caption(photo['attribution'])
            else: c1.caption('Photo unavailable')
            c2.markdown(f'**{common}**  \n*{scientific}*')
            if c2.button('Select',key='pick_'+scientific,disabled=taxon is None):
                st.session_state.selected_taxon=taxon
                st.session_state.selected_name=scientific
                st.session_state.pop('result',None)
                st.rerun()
    else:
        query=st.text_input('Common or scientific name')
        try: taxa=get('/taxa/autocomplete',{'q':query,'taxon_id':47792,'per_page':15})['results'] if len(query)>2 else []
        except Exception as e: st.error(f'Species lookup failed: {e}'); st.stop()
        taxa=[x for x in taxa if x.get('rank')=='species']
        candidate=st.selectbox('Confirm species',taxa,format_func=lambda x:f"{x.get('preferred_common_name') or x['name']} — {x['name']}") if taxa else None
        if candidate and st.button('Select species',type='primary'):
            st.session_state.selected_taxon=candidate
            st.session_state.selected_name=candidate['name']
            st.session_state.pop('result',None)
            st.rerun()
    st.info('Select a species to continue.')
    st.stop()
st.subheader('2. Find photography sites')
st.success(f"Selected: {t.get('preferred_common_name') or t['name']} — {t['name']}")
if st.button('← Change species'):
    st.session_state['saved_settings']={k:st.session_state[k] for k in ('origin','radius','years','accuracy','cluster','grade','sort','limit','location_mode') if k in st.session_state}
    for key in ('selected_taxon','selected_name','result'):
        st.session_state.pop(key,None)
    st.rerun()
for k,v in st.session_state.get('saved_settings',{}).items():
    if k not in st.session_state: st.session_state[k]=v
location_mode=st.radio('Starting location',['Enter a place','Use my current location'],key='location_mode',horizontal=True)
center_gps=None
if location_mode=='Use my current location':
    st.caption('Your browser will ask for permission. Coordinates are used for this search and sent to iNaturalist; they are not saved to a file.')
    if st.button('Refresh GPS location'):
        st.session_state.pop('gps_center',None)
        st.session_state['gps_attempt']=st.session_state.get('gps_attempt',0)+1
    if 'gps_center' not in st.session_state:
        loc=get_geolocation(component_key=f"gps_{st.session_state.get('gps_attempt',0)}")
        if isinstance(loc,dict) and isinstance(loc.get('coords'),dict):
            coords=loc['coords']
            try:
                lat,lon=float(coords['latitude']),float(coords['longitude'])
                if -90<=lat<=90 and -180<=lon<=180:
                    st.session_state['gps_center']=(lat,lon)
            except (KeyError,TypeError,ValueError): pass
    center_gps=st.session_state.get('gps_center')
    if center_gps is None: st.info('Waiting for location permission or GPS. If unavailable, allow location in Safari settings or select Enter a place.')
    else: st.success(f'Current location: {center_gps[0]:.5f}, {center_gps[1]:.5f}')
else:
    st.session_state.pop('gps_center',None)
with st.expander('Search settings',expanded=False):
    st.caption('Adjust your starting place, radius and observation filters.')
    origin=st.text_input('Starting place','Battersea, London',key='origin',disabled=location_mode=='Use my current location'); radius=st.slider('Radius (km)',5,250,50,key='radius'); years=st.slider('Years of records',1,10,5,key='years'); accuracy=st.slider('Maximum GPS uncertainty (m)',25,500,100,key='accuracy'); cluster=st.slider('Site clustering distance (m)',100,1000,300,key='cluster'); grade=st.checkbox('Research Grade only',True,key='grade'); sort=st.radio('Rank by',['Balanced','Reliability','Distance'],key='sort'); limit=st.slider('Maximum records to retrieve',200,5000,2000,200,key='limit')
if st.button('Find photography sites',type='primary',disabled=location_mode=='Use my current location' and center_gps is None):
    st.session_state.pop('result',None)
    st.session_state['map_search_id']=st.session_state.get('map_search_id',0)+1
    try:
        center=center_gps if location_mode=='Use my current location' else geocode(origin)
        if location_mode=='Use my current location': origin='Current GPS location'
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
                    x,y=g['coordinates']; rows.append(dict(id=o['id'],lat=y,lon=x,day=dt,user=u['id'],accuracy=acc,photo=(o.get('photos') or [{}])[0].get('url'),attribution=(o.get('photos') or [{}])[0].get('attribution'),observer=u.get('login'),url=f"https://www.inaturalist.org/observations/{o['id']}"))
                if not obs or fetched>=total: break
        st.session_state.result=(rows,total,fetched,center,t['name'],sort,cluster,years,radius,origin)
    except Exception as e: st.error(f'Live search failed: {e}'); st.stop()
if 'result' not in st.session_state or st.session_state.result[4]!=t['name']: st.stop()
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
st.caption('Tap a row in the ranking to zoom to that site and show its observation photographs below the map. Tap the selected row again to return to the overview.')
search_id=st.session_state.get('map_search_id',0)
event=st.dataframe(s[['rank','km','score','years','days','observers','records','latest']].round(1),hide_index=True,use_container_width=True,on_select='rerun',selection_mode='single-row',key=f'ranking_{search_id}_{name}')
selected=event.selection.rows
focus=s.iloc[selected[0]] if selected and selected[0]<len(s) else None
m=folium.Map(location=[float(focus.lat),float(focus.lon)] if focus is not None else [a,b],zoom_start=16 if focus is not None else 9)
folium.Marker([a,b],tooltip='Starting place',icon=folium.Icon(color='blue')).add_to(m)
visible=s.head(100)
if focus is not None and focus['rank']>100: visible=pd.concat([visible,s.iloc[[selected[0]]]])
for r in visible.itertuples():
    active=focus is not None and r.site==focus.site
    folium.Marker([r.lat,r.lon],tooltip=f'Site {r.rank} · {r.score:.0f}/100',popup=folium.Popup(f'Site {r.rank}<br><a href="{maps(r.lat,r.lon)}" target="_blank">Google Maps</a>',max_width=250),icon=folium.Icon(color='red' if active else 'green')).add_to(m)
    if active: folium.CircleMarker([r.lat,r.lon],radius=16,color='#d62728',fill=False,weight=3).add_to(m)
if focus is not None:
    st.success(f"Selected site {int(focus['rank'])} · {focus.km:.1f} km · reliability {focus.score:.0f}/100")
    st.link_button('Navigate to selected site in Google Maps',maps(focus.lat,focus.lon))
else: st.caption('Overview: up to 100 highest-ranked sites. Select any ranking row to view its location.')
st_folium(m,height=480,use_container_width=True,returned_objects=[],key=f'map_{search_id}_{name}_{int(focus.site) if focus is not None else "overview"}')
if focus is not None:
    st.subheader(f"Observation photographs — Site {int(focus['rank'])}")
    site_obs=df[df.site==focus.site].sort_values('day',ascending=False).drop_duplicates('id')
    photographed=site_obs[site_obs.photo.notna() & site_obs.photo.ne('')]
    st.caption(f"{len(photographed)} photographed observations among {len(site_obs)} eligible records at this site. Most recent first.")
    if photographed.empty:
        st.info('No photographs available for this site in the retrieved records.')
    else:
        count=st.select_slider('Photographs to show',options=[6,12,24,48,96],value=6,key=f'gallery_count_{search_id}_{name}_{int(focus.site)}')
        for offset in range(0,min(count,len(photographed)),2):
            cols=st.columns(2)
            for col,o in zip(cols,photographed.iloc[offset:min(offset+2,count)].itertuples()):
                with col:
                    st.image(o.photo.replace('/square.','/medium.'),use_container_width=True)
                    st.markdown(f"**{o.day.date()}** · GPS ±{o.accuracy} m")
                    attribution=getattr(o,'attribution',None)
                    observer=getattr(o,'observer',None)
                    if isinstance(attribution,str) and attribution: st.caption(attribution)
                    elif isinstance(observer,str) and observer: st.caption(f'Observer: {observer}')
                    st.markdown(f'[View original observation]({o.url})')
        if len(photographed)>count: st.caption('Increase the photograph count above to browse more records.')
else:
    st.info('Select a ranked site to see its observation photographs directly below the map.')
s['google_maps']=[maps(r.lat,r.lon) for r in s.itertuples()]; st.download_button('Export all sites (CSV)',s.to_csv(index=False),'dragonfly_sites.csv','text/csv')
st.caption('Data: iNaturalist contributors. Photos link to original records; verify identification yourself. Respect access restrictions and sensitive habitats.')
