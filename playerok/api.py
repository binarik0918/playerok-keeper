import requests

URL = "https://playerok.com/graphql"
VIEWER = "query viewer { viewer { id username balance { %s } } }"
BALANCE_FIELDS = ("value available frozen pendingIncome", "value")
DEAL_FIELDS = "id status direction item { id name price } user { id username }"
DEALS = ("query deals($pagination: Pagination, $filter: ItemDealFilter!) { "
         "deals(pagination: $pagination, filter: $filter) { edges { node { %s } } } }") % DEAL_FIELDS
DEAL = "query deal($id: UUID) { deal(id: $id) { %s } }" % DEAL_FIELDS


class PlayerokError(Exception):
    pass


def make_cookies(value: str) -> str:
    value = value.strip()
    if value.lower().startswith("cookie:"):
        value = value[7:].strip()
    if value.startswith("eyJ") and "=" not in value.split(".")[0]:
        value = "token=" + value
    names = [part.split("=")[0].strip() for part in value.split(";")]
    if "token" not in names or not value.isascii():
        return ""
    return value


class PlayerokAPI:
    def __init__(self, cookies: str, user_agent: str):
        self.user_id = None
        self.headers = {
            "Cookie": cookies,
            "User-Agent": user_agent,
            "Accept": "application/json",
            "Origin": "https://playerok.com",
            "Referer": "https://playerok.com/",
            "apollo-require-preflight": "true",
            "apollographql-client-name": "web",
        }

    def graphql(self, query: str, variables: dict = None, operation_name: str = None) -> dict:
        payload = {"query": query, "variables": variables or {}}
        if operation_name:
            payload["operationName"] = operation_name
        try:
            r = requests.post(URL, json=payload, headers=self.headers, timeout=20, allow_redirects=False)
        except requests.RequestException as e:
            raise PlayerokError(f"нет связи с Playerok ({type(e).__name__})") from None
        if r.status_code == 403:
            raise PlayerokError("сайт не пустил запрос (403): обновите cookie и проверьте User-Agent")
        try:
            answer = r.json()
        except ValueError:
            raise PlayerokError(f"неожиданный ответ сайта (HTTP {r.status_code})") from None
        if answer.get("errors"):
            raise PlayerokError(str(answer["errors"][0].get("message") or "ошибка запроса")[:200])
        return answer.get("data") or {}

    def get_account(self) -> dict:
        error = None
        for fields in BALANCE_FIELDS:
            try:
                viewer = self.graphql(VIEWER % fields, operation_name="viewer").get("viewer")
            except PlayerokError as e:
                error = e
                continue
            if not viewer or not viewer.get("username"):
                raise PlayerokError("cookie не подошли или устарели")
            self.user_id = viewer["id"]
            return {"id": viewer["id"], "username": viewer["username"], "balance": viewer.get("balance") or {}}
        raise error

    def get_orders(self, limit: int = 10) -> list:
        variables = {"pagination": {"first": max(1, min(int(limit), 24))},
                     "filter": {"userId": self.user_id or self.get_account()["id"]}}
        data = self.graphql(DEALS, variables, "deals")
        return [edge["node"] for edge in (data.get("deals") or {}).get("edges", [])]

    def get_order(self, order_id: str) -> dict:
        return self.graphql(DEAL, {"id": order_id}, "deal").get("deal")
