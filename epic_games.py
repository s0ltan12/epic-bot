import requests
from datetime import datetime, timezone

EPIC_API_URL = (
    "https://store-site-backend-static.ak.epicgames.com/"
    "freeGamesPromotions"
)

PARAMS = {
    "locale": "ar-EG",
    "country": "EG",
    "allowCountries": "EG"
}


def get_free_offers(offer_groups):
    if not offer_groups:
        return []

    free_offers = []

    for group in offer_groups:
        for offer in group.get("promotionalOffers", []):
            discount = (
                offer.get("discountSetting", {})
                .get("discountPercentage")
            )

            if discount == 0:
                free_offers.append(offer)

    return free_offers


def _clean_slug(slug):
    if not slug or not isinstance(slug, str):
        return None

    slug = slug.strip().strip("/")

    if not slug or slug in ("[]", "null", "None"):
        return None

    if slug.endswith("/home"):
        slug = slug[: -len("/home")]

    if "/" in slug:
        return None

    return slug


def _mapping_slugs(game):
    slugs = []

    catalog_ns = game.get("catalogNs") or {}
    for mapping in (catalog_ns.get("mappings") or []):
        slugs.append(mapping.get("pageSlug"))

    offer_mappings = game.get("offerMappings") or []
    if isinstance(offer_mappings, list):
        for mapping in offer_mappings:
            if isinstance(mapping, dict):
                slugs.append(mapping.get("pageSlug"))

    return slugs


def get_game_url(game):
    candidates = _mapping_slugs(game)
    candidates.append(game.get("urlSlug"))
    candidates.append(game.get("productSlug"))

    for raw in candidates:
        slug = _clean_slug(raw)
        if slug:
            return f"https://store.epicgames.com/en-US/p/{slug}"

    return "https://store.epicgames.com/en-US/free-games"


def get_game_image(game):
    images = game.get("keyImages") or []

    preferred_types = [
        "OfferImageWide",
        "DieselStoreFrontWide",
        "Thumbnail",
    ]

    for image_type in preferred_types:
        for image in images:
            if image.get("type") == image_type:
                return image.get("url")

    if images:
        return images[0].get("url")

    return None


def parse_games(elements):
    games = []
    now = datetime.now(timezone.utc)

    for game in elements:
        promotions = game.get("promotions") or {}

        current_offers = get_free_offers(
            promotions.get("promotionalOffers")
        )

        upcoming_offers = get_free_offers(
            promotions.get("upcomingPromotionalOffers")
        )

        offer = None
        status = None

        for candidate in current_offers:
            end_date = candidate.get("endDate")

            if end_date:
                try:
                    end = datetime.fromisoformat(
                        end_date.replace("Z", "+00:00")
                    )

                    if end <= now:
                        continue
                except ValueError:
                    pass

            offer = candidate
            status = "FREE_NOW"
            break

        if offer is None:
            for candidate in upcoming_offers:
                start_date = candidate.get("startDate")

                if start_date:
                    try:
                        start = datetime.fromisoformat(
                            start_date.replace("Z", "+00:00")
                        )

                        if start < now:
                            continue
                    except ValueError:
                        pass

                offer = candidate
                status = "COMING_SOON"
                break

        if offer is None:
            continue

        games.append({
            "id": game.get("id"),
            "title": game.get("title", "Unknown Game"),
            "description": game.get("description") or "",
            "image": get_game_image(game),
            "url": get_game_url(game),
            "status": status,
            "start_date": offer.get("startDate"),
            "end_date": offer.get("endDate"),
        })

    return games


def get_free_games():
    response = requests.get(
        EPIC_API_URL,
        params=PARAMS,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    elements = (
        data.get("data", {})
        .get("Catalog", {})
        .get("searchStore", {})
        .get("elements", [])
    )

    return parse_games(elements)


if __name__ == "__main__":
    try:
        games = get_free_games()

        print(f"\nFound {len(games)} free offers\n")

        for game in games:
            print("=" * 50)
            print("Name:", game["title"])
            print("Status:", game["status"])
            print("URL:", game["url"])
            print("Image:", game["image"])
            print("Start:", game["start_date"])
            print("End:", game["end_date"])

    except requests.RequestException as error:
        print("Epic API request failed:", error)

    except (ValueError, KeyError) as error:
        print("Could not parse Epic response:", error)
