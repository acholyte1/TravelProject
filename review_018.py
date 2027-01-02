"""검토 후보 계산. 마이그레이션에서도 사용한다."""
from purpose_018 import normalize_visit, review_candidates


def prepare_reviews(data):
    trips={t["id"]:t for t in data["trips"]}
    decisions={(kind,r["life_visit_id"],r["ordinary_visit_id"]):r["state"]
               for kind,key in (("country","country_reviews"),("location","city_reviews")) for r in data.get(key,[])}
    rows={kind:[normalize_visit(r,trips[r["trip_id"]]) for r in data[key] if r["trip_id"] in trips]
          for kind,key in (("country","country_visits"),("location","city_visits"))}
    candidates=[]
    for kind,visits in rows.items():
        candidates.extend(review_candidates(kind,visits,decisions))
    return trips,rows,candidates
