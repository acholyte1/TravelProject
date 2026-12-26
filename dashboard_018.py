"""018 typed dashboard, separate from 017 compatibility until verified cutover."""
from collections import Counter, defaultdict
from datetime import date
from dashboard import DURATION_LABELS, YEAR_METRICS as BASE_YEAR_METRICS, days_in_year, duration, highlight, mean, percent, valid_range, date_years
from purpose_018 import (ACTUAL, TRAVEL, PURPOSE_LABELS, UNREVIEWED, normalize_visit, first_groups,
                         review_candidates, duplicate_ids, visit_events, rollup, safe_date, periods_may_overlap)

STATUS_LABELS = PURPOSE_LABELS
YEAR_METRICS = BASE_YEAR_METRICS + (("valid_country_visits", "유효 국가 방문 횟수", "회"),
                                   ("valid_city_visits", "유효 도시 방문 횟수", "회"))


def load_dashboard(cursor):
    queries = {
        "regions": "SELECT region_id AS id,region_name_ko AS name FROM region_list ORDER BY region_id",
        "countries": """SELECT country_id AS id,country_name AS en,COALESCE(NULLIF(country_name_ko,''),country_name) AS name,
                         region_id,visit_status AS legacy_status,pick_yn,map_code FROM country_list""",
        "cities": """SELECT location_id AS id,country_id,COALESCE(NULLIF(location_name_ko,''),location_name) AS name,
                    visit_status AS legacy_status,pick_yn FROM location_list""",
        "trips": """SELECT trip_id AS id,trip_name AS name,in_date AS `start`,out_date AS `end`,
                    calendar_visible_yn AS visible,trip_type FROM trip_list WHERE is_deleted=0""",
        "country_visits": """SELECT v.trip_country_id AS visit_id,v.trip_id,v.country_id AS id,v.country_id,
                       v.in_date AS `start`,v.out_date AS `end`,s.country_score AS score,p.purpose
                       FROM trip_country_list v JOIN trip_country_purpose_view p USING(trip_country_id)
                       LEFT JOIN trip_country_score s USING(trip_country_id)""",
        "city_visits": """SELECT v.trip_location_id AS visit_id,v.trip_id,v.location_id AS id,v.country_id,v.trip_country_id,
                       v.location_in AS `start`,v.location_out AS `end`,s.location_score AS score,v.memo,
                       EXISTS(SELECT 1 FROM trip_location_url u WHERE u.trip_location_id=v.trip_location_id) AS has_link,p.purpose
                       FROM trip_location_list v JOIN trip_location_purpose_view p USING(trip_location_id)
                       LEFT JOIN trip_location_score s USING(trip_location_id)""",
        "country_reviews": "SELECT life_visit_id,ordinary_visit_id,state FROM trip_country_review",
        "city_reviews": "SELECT life_visit_id,ordinary_visit_id,state FROM trip_location_review",
    }
    result = {}
    for key, sql in queries.items():
        cursor.execute(sql)
        result[key] = list(cursor.fetchall())
    return result


def master_status(item, purposes, allow_legacy=False, child_pick=False):
    """Mirror SQL summary views. Legacy TRIP/WORK applies only to no actual visit."""
    actual = [p for p in purposes if p in ACTUAL]
    if actual:
        return rollup(actual)
    if allow_legacy and item.get("legacy_status") in ("TRIP", "WORK"):
        return item["legacy_status"]
    return rollup([p for p in purposes if p == "PICK"], allow_legacy and (item.get("pick_yn") == "Y" or child_pick))


def groups(rows):
    result = defaultdict(list)
    for v in rows:
        result[v["id"]].append(v)
    return result


def country_events(countries, cities):
    """Country arrivals take precedence only in years with country evidence.

    Build the country/city union before year slicing. A city supplements the
    years not covered by country rows of its trip and recorded country;
    undated country rows cannot mask observed city years. Preserve original
    dates/first bounds and the trip-ID union. Aliases on country evidence
    retain the exact ordinary city endpoint for explicitly reviewed links.
    """
    by_trip_country=defaultdict(list)
    result=[]
    for v in countries:
        if v["purpose"] not in ACTUAL:
            continue
        row=dict(v,represented_visits={})
        by_trip_country[(v["trip_id"],v["country_id"])].append(row)
        result.append(row)
    for v in cities:
        if v["purpose"] not in ACTUAL:
            continue
        parents=by_trip_country[(v["trip_id"],v["country_id"])]
        years=set(v["years"])
        covered=set()
        alias=("city",v["visit_id"])
        for parent in parents:
            shared=years.intersection(parent["years"])
            covered.update(shared)
            if shared and v["purpose"] in TRAVEL:
                parent["represented_visits"][alias]=frozenset(shared)
        remaining=years-covered
        if remaining or not parents:
            result.append(dict(v,id=v["country_id"],visit_id=alias,score=None,
                               years=tuple(sorted(remaining))))
    return result


def rank(rows, master, status_by_id, rated_rows, suppressed, sort, year, *, country=False):
    arrivals=groups(rows)
    scores_by_id=groups(rated_rows)
    result=[]
    for ident in sorted(set(arrivals)|{i for i,p in status_by_id.items() if p=="LIFE"}):
        if ident not in master:
            continue
        visits=arrivals[ident]
        scores=[v["score"] for v in scores_by_id[ident] if v["score"] is not None]
        latest=max((v["visit_date"] for v in visits if v["visit_date"]),default=None)
        result.append(dict(id=ident,name=master[ident]["name"],count=len({v["trip_id"] for v in visits}),
                           revisit_events=len(visit_events(visits,suppressed,year,country=country)),avg=mean(scores),scores=len(scores),
                           latest=latest,unlimited=status_by_id.get(ident)=="LIFE"))
    def key(item):
        latest=item["latest"].toordinal() if item["latest"] else 0
        if sort=="score":
            order=(item["avg"] is None,-(item["avg"] or 0),-item["scores"],-item["count"])
        elif sort=="latest":
            order=(-latest,-item["count"])
        else:
            order=(-item["count"],-latest)
        return (*order,item["name"].casefold(),item["id"])
    result.sort(key=key)
    return dict(finite=[r for r in result if not r["unlimited"]],unlimited=[r for r in result if r["unlimited"]])


def ratings(rows, ranking):
    scores=[r["score"] for r in rows if r["score"] is not None]
    counts=Counter(scores)
    best=sorted((r for r in ranking["finite"]+ranking["unlimited"] if r["avg"] is not None),
                key=lambda r:(-r["avg"],-r["scores"],r["name"].casefold(),r["id"]))
    return dict(average=mean(scores),rated=len(scores),total=len(rows),rate=percent(len(scores),len(rows)),
                unrated=len(rows)-len(scores),distribution=[dict(label=str(n),value=counts[n]) for n in range(1,11)],top=best[:5])


def build_dashboard(data, filters):
    cs={r["id"]:r for r in data["countries"]}; ls={r["id"]:r for r in data["cities"]}
    trips={t["id"]:dict(t,start=safe_date(t["start"]),end=safe_date(t["end"])) for t in data["trips"]}
    cv=[normalize_visit(v,trips[v["trip_id"]]) for v in data["country_visits"] if v["id"] in cs and v["trip_id"] in trips]
    lv=[normalize_visit(v,trips[v["trip_id"]]) for v in data["city_visits"] if v["id"] in ls and v["country_id"] in cs and v["trip_id"] in trips]
    decisions={(kind,r["life_visit_id"],r["ordinary_visit_id"]):r["state"]
               for kind,key in (("country","country_reviews"),("location","city_reviews")) for r in data.get(key,[])}
    reviews_c=review_candidates("country",cv,decisions); reviews_l=review_candidates("location",lv,decisions)
    suppressed_l=duplicate_ids(reviews_l)
    suppressed_c=duplicate_ids(reviews_c)|{("city",v):{("city",ordinary):ys for ordinary,ys in links.items()}
                                          for v,links in suppressed_l.items()}
    # Resolve confirmed identities before ANY filter; visit_events chooses
    # the representative only from evidence still visible in the scope.
    calendar_only=filters.get("calendar_only",True)
    visible={i:t for i,t in trips.items() if not calendar_only or t["visible"]=="Y"}
    all_cv=[v for v in cv if v["trip_id"] in visible]; all_lv=[v for v in lv if v["trip_id"] in visible]
    all_ca=country_events(all_cv,all_lv)
    year_options={y for t in visible.values() if t["trip_type"] in TRAVEL for y in date_years(t)}
    year_options.update(y for v in all_cv+all_lv if v["purpose"] in ACTUAL for y in v["years"])
    year=filters.get("year") if filters.get("year") in year_options else None
    region=filters.get("region_id"); wanted_status=filters.get("status"); exclude=filters.get("exclude_domestic",False)
    tids=set(filters.get("trip_id",())); cids=set(filters.get("country_id",())); lids=set(filters.get("location_id",()))
    domestic={i for i,c in cs.items() if c["en"].strip().casefold()=="korea republic"}
    historical=year is not None or bool(tids)
    # Legacy master status is a no-actual-record fallback only in all-period scope.
    def geographic(cid):
        c=cs[cid]
        return (not exclude or cid not in domestic) and (not cids or cid in cids) and (region is None or c["region_id"]==region or (region=="unclassified" and c["region_id"] is None))
    candidate={i for i in visible if not tids or i in tids}
    selected_parents={ls[i]["country_id"] for i in lids if i in ls}|{v["country_id"] for v in all_lv if v["id"] in lids}
    eligible_l=[v for v in all_lv if v["trip_id"] in candidate and geographic(v["country_id"]) and (not lids or v["id"] in lids)]
    eligible_c=[v for v in all_cv if v["trip_id"] in candidate and geographic(v["country_id"]) and
                (not lids or (v["trip_id"],v["country_id"]) in {(x["trip_id"],x["country_id"]) for x in eligible_l})]
    def fits(v):
        return year is None or (v["purpose"] in ACTUAL and year in v["years"])
    cl=[v for v in eligible_l if fits(v)]; cc=[v for v in eligible_c if fits(v)]
    # Master candidates follow geographic filters, or the actual observed history for historical scope.
    country_purposes=defaultdict(list); city_purposes=defaultdict(list)
    for v in cc+cl:
        country_purposes[v["country_id"]].append(v["purpose"])
    for v in cl:
        city_purposes[v["id"]].append(v["purpose"])
    city_master={i:m for i,m in ls.items() if i in city_purposes or (not historical and geographic(m["country_id"]) and (not lids or i in lids))}
    country_master={i:m for i,m in cs.items() if i in country_purposes or (not historical and geographic(i) and (not lids or i in selected_parents))}
    # If a hidden-only LIFE visit exists, do not resurrect the legacy LIFE flag.
    lst={i:master_status(m,city_purposes[i],not historical) for i,m in city_master.items()}
    child_picks={m["country_id"] for i,m in city_master.items() if lst[i]=="PICK"}
    cst={i:master_status(m,country_purposes[i],not historical,i in child_picks) for i,m in country_master.items()}
    # Country evidence includes cities even if their own representative status differs.
    eligible_ca=country_events(eligible_c,eligible_l)
    cca=[v for v in eligible_ca if fits(v)]
    # Annual table rows use the representative status of each individual
    # year, just like a directly selected year. Keep the original eligible
    # evidence before applying the all-period representative status.
    annual_data={"country":defaultdict(list),"city":defaultdict(list)}
    annual_status={"country":defaultdict(list),"city":defaultdict(list)}
    for prefix,source in (("country",eligible_c+eligible_l),("city",eligible_l)):
        for v in source:
            if v["purpose"] in ACTUAL:
                ident=v["country_id"] if prefix=="country" else v["id"]
                for y in v["years"]:
                    if year is None or y==year:
                        annual_status[prefix][y,ident].append(v["purpose"])
    for prefix,source in (("country",eligible_ca),("city",eligible_l)):
        for v in source:
            if v["purpose"] in ACTUAL:
                for y in v["years"]:
                    if (year is None or y==year) and (not wanted_status or
                            rollup(annual_status[prefix][y,v["id"]])==wanted_status):
                        annual_data[prefix][y].append(v)
    all_eligible={"country":groups(eligible_ca),"city":groups(v for v in eligible_l if v["purpose"] in ACTUAL)}
    if wanted_status:
        # Purpose selection is destination representative state in the current scope.
        country_master={i:m for i,m in country_master.items() if cst[i]==wanted_status}
        city_master={i:m for i,m in city_master.items() if lst[i]==wanted_status}
        cst={i:cst[i] for i in country_master}; lst={i:lst[i] for i in city_master}
        cca=[v for v in cca if v["id"] in cst]
        eligible_ca=[v for v in eligible_ca if v["id"] in cst]
        cc=[v for v in cc if v["id"] in cst]; cl=[v for v in cl if v["id"] in lst]
        eligible_c=[v for v in eligible_c if v["id"] in cst]; eligible_l=[v for v in eligible_l if v["id"] in lst]
    # Country visit count = distinct trip IDs across both source tables.
    rated_c=[v for v in cc if v["purpose"] in ACTUAL]; rated_l=[v for v in cl if v["purpose"] in ACTUAL]
    # Add country evidence for rank even where country row is present but date filter removed it.
    rc=rank(cca,cs,cst,rated_c,suppressed_c,filters.get("sort","count"),year,country=True)
    rl=rank(rated_l,ls,lst,rated_l,suppressed_l,filters.get("sort","count"),year)
    observed_c={v["id"] for v in cca}; observed_l={v["id"] for v in rated_l}
    full_dest=defaultdict(set)
    for v in all_cv+all_lv:
        if v["purpose"] in ACTUAL: full_dest[v["trip_id"]].add(v["country_id"])
    base_metric_trips=[t for i,t in visible.items() if i in candidate and t["trip_type"] in TRAVEL
                       and (not exclude or not full_dest[i] or not full_dest[i]<=domestic)]
    destination_filtered=bool(region is not None or cids or lids or wanted_status)
    selected_trip_ids={v["trip_id"] for v in cca+rated_l}
    metric_trips=[t for t in base_metric_trips if (year is None or year in date_years(t))
                  and (not destination_filtered or t["id"] in selected_trip_ids)]
    yearly=defaultdict(lambda:dict(count=0,days=0,countries=set(),cities=set(),new_countries=set(),new_cities=set(),valid_country_visits=0,valid_city_visits=0))
    monthly=Counter(); durations=Counter(); total_days=0; complete=0
    for t in metric_trips:
        if t["start"] and (year is None or t["start"].year==year):
            monthly[t["start"].month]+=1
        if valid_range(t):
            complete+=1; d=duration(t)
            durations[DURATION_LABELS[0 if d==0 else 1 if d<=3 else 2 if d<=7 else 3 if d<=14 else 4]]+=1
            for y in date_years(t):
                if year is None or year==y:
                    total_days+=days_in_year(t,y)
    annual_trip_ids=defaultdict(set)
    for by_year in annual_data.values():
        for y,visits in by_year.items():
            annual_trip_ids[y].update(v["trip_id"] for v in visits)
    for t in base_metric_trips:
        for y in date_years(t):
            if (year is not None and y!=year) or (destination_filtered and t["id"] not in annual_trip_ids[y]):
                continue
            if t["start"] and t["start"].year==y:
                yearly[y]["count"]+=1
            if valid_range(t):
                yearly[y]["days"]+=days_in_year(t,y)
    unresolved_first={}; inferred={}; unresolved_years={}
    for prefix,raw,selected,eligible,suppressed in (("country",all_ca,cca,eligible_ca,suppressed_c),
                    ("city",[v for v in all_lv if v["purpose"] in ACTUAL],rated_l,[v for v in eligible_l if v["purpose"] in ACTUAL],suppressed_l)):
        first=first_groups(raw); sel=groups(selected); elig=groups(eligible)
        unresolved_first[prefix]=0; inferred[prefix]=sum(v["inferred_year"] for v in selected); unresolved_years[prefix]=sum(not v["years"] for v in eligible)
        plural="countries" if prefix=="country" else "cities"
        for y,annual_visits in annual_data[prefix].items():
            for ident,visits in groups(annual_visits).items():
                events=visit_events(visits,suppressed,y,country=prefix=="country")
                if not events:
                    continue
                yearly[y][plural].add(ident)
                yearly[y][f"valid_{prefix}_visits"]+=len(events)
                if ident in first:
                    fy,possible,exact=first[ident]
                    chosen={v["visit_id"] for v in all_eligible[prefix][ident]}
                    if fy==y and chosen & possible and (exact or possible<=chosen):
                        yearly[y]["new_"+plural].add(ident)
        # First-visit uncertainty badges describe the current summary scope.
        for ident in sel:
            if ident not in first: continue
            fy,possible,exact=first[ident]; chosen={v["visit_id"] for v in elig[ident]}
            if chosen & possible:
                if fy is None: unresolved_first[prefix]+=1
                elif (year is None or fy==year) and not (exact or possible<=chosen):
                    unresolved_first[prefix]+=1
    if year is not None: yearly[year]
    if yearly:
        for y in range(min(yearly),max(yearly)+1): yearly[y]
    years=[dict(year=y,**{k:len(v) if isinstance(v,set) else v for k,v in row.items()}) for y,row in sorted(yearly.items())]
    streak=best=0
    for y in years:
        streak=streak+1 if y["count"] else 0; best=max(best,streak)
    def revisit(ranking):
        eligible=[r for r in ranking["finite"]+ranking["unlimited"] if r["revisit_events"]]
        n=sum(r["revisit_events"]>=2 for r in eligible)
        return dict(count=n,total=len(eligible),rate=percent(n,len(eligible)))
    region_rows=[]
    for rid,name in [(r["id"],r["name"]) for r in data["regions"]]+[(None,"미분류")]:
        registered=[i for i,c in cs.items() if c["region_id"]==rid and geographic(i) and (not lids or i in selected_parents)]
        if registered:
            visited=sum(i in observed_c or (not historical and cst.get(i) in ACTUAL) for i in registered)
            wants=sum(cst.get(i)=="PICK" for i in registered)
            want_cities=sum(lst[i]=="PICK" and cs[ls[i]["country_id"]]["region_id"]==rid for i in lst if ls[i]["country_id"] in cs)
            region_rows.append(dict(name=name,total=len(registered),visited=visited,want=wants,want_cities=want_cities,percent=percent(visited,len(registered))))
    highlights,gap=highlight(metric_trips,rated_c,rated_l)
    selected_review_keys={("country",v["visit_id"]) for v in cc}|{("location",v["visit_id"]) for v in cl}
    selected_review_keys.update(("location",v["visit_id"][1]) for v in cca if isinstance(v["visit_id"],tuple))
    def review_in_year(r):
        if year is None or r.get("stale") or not r["can_duplicate"]:
            return True
        window=(date(year,1,1),date(year,12,31))
        return periods_may_overlap(r["life_period"],window) and periods_may_overlap(r["ordinary_period"],window)
    queue=[r for r in reviews_c+reviews_l if r["state"]==UNREVIEWED and review_in_year(r)
           and ((r["kind"],r["life_id"]) in selected_review_keys or (r["kind"],r["ordinary_id"]) in selected_review_keys)]
    country_counts={r["id"]:r["count"] for r in rc["finite"]+rc["unlimited"]}
    map_rows=[dict(id=i,name=m["name"],map_code=m.get("map_code"),status=cst[i],count=country_counts.get(i,0)) for i,m in country_master.items() if cst[i]]
    return dict(status_counts=[dict(code=k,label=v,countries=sum(x==k for x in cst.values()),cities=sum(x==k for x in lst.values())) for k,v in STATUS_LABELS.items()],
                purpose_counts=[dict(code=k,label=v,countries=len({x["country_id"] for x in cc+cl if x["purpose"]==k}),cities=len({x["id"] for x in cl if x["purpose"]==k})) for k,v in STATUS_LABELS.items()],
                region_rows=region_rows,country_count=len(observed_c),city_count=len(observed_l),trip_count=len(metric_trips),total_days=total_days,
                incomplete=len(metric_trips)-complete,trip_average=mean([duration(t) for t in metric_trips if valid_range(t)]),years=years,streak=best,
                monthly=[dict(label=f"{m}월",value=monthly[m]) for m in range(1,13)],durations=[dict(label=k,value=durations[k]) for k in DURATION_LABELS],
                rankings=dict(country=rc,city=rl),ratings=dict(country=ratings(rated_c,rc),city=ratings(rated_l,rl)),revisits=dict(country=revisit(rc),city=revisit(rl)),
                highlights=highlights,gap=gap,completeness=[dict(label=l,count=n,total=d,rate=percent(n,d)) for l,n,d in (
                    ("도시 방문 메모",sum(bool((v.get("memo") or "").strip()) for v in cl),len(cl)),("도시 방문 외부 링크",sum(bool(v.get("has_link")) for v in cl),len(cl)),
                    ("국가 방문 평점",sum(v["score"] is not None for v in rated_c),len(rated_c)),("도시 방문 평점",sum(v["score"] is not None for v in rated_l),len(rated_l)))],
                year_options=sorted(year_options,reverse=True),selected_year=year,has_open_visits=any(v["purpose"]=="LIFE" for v in cc+cl),
                historical_scope=historical,hidden_count=len(trips)-len(visible),selected_hidden_count=sum(i in trips and i not in visible for i in tids),
                unknown_destination_count=sum(not full_dest[i] for i in candidate),unresolved_years=unresolved_years,inferred_years=inferred,unresolved_first=unresolved_first,
                map_rows=map_rows,unreviewed_count=len(queue),unreviewed_queue=queue,all_unreviewed_count=sum(r["state"]==UNREVIEWED for r in reviews_c+reviews_l))
