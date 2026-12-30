# simplify: complementing NOT (x = y) drops the grouping, so the output re-parses to a different tree

**Before you file an issue**

Reproduced on main, commit `a3884168f639633fa8f64334bf63e4b343bedfe2` (version `30.19.1.dev8`). The rule lives in the dialect independent optimizer, so read and write dialects do not matter: the same output comes out of postgres, duckdb, bigquery, snowflake, spark and mysql.

**Fully reproducible code snippet**

```python
import duckdb
from sqlglot import parse_one
from sqlglot.optimizer.simplify import simplify

sql = "SELECT c = NOT (a = b) FROM t"
out = simplify(parse_one(sql)).sql()
print("simplified:", out)
print("input  tree:", parse_one(sql).selects[0].sql(), "->", type(parse_one(sql).selects[0]).__name__)
print("output tree:", parse_one(out).selects[0].sql(), "->", type(parse_one(out).selects[0]).__name__)

con = duckdb.connect()
con.execute("CREATE TABLE t AS SELECT * FROM (VALUES (1,1,TRUE),(1,2,TRUE),(1,1,FALSE),(1,2,FALSE)) v(a,b,c)")
print("duckdb original  :", con.execute(sql).fetchall())
try:
    print("duckdb simplified:", con.execute(out).fetchall())
except Exception as e:
    print("duckdb simplified:", type(e).__name__, str(e).splitlines()[0])
```

Output:

```
simplified: SELECT c = a <> b FROM t
input  tree: c = NOT (a = b) -> EQ
output tree: c = a <> b -> NEQ
duckdb original  : [(False,), (True,), (True,), (False,)]
duckdb simplified: ParserException Parser Error: syntax error at or near "<>"
```

Two things go wrong. SQLGlot's own parser reads the simplified SQL back as `NEQ(EQ(c, a), b)`, that is `(c = a) <> b`, while the input was `EQ(c, Not(EQ(a, b)))`, that is `c = (a <> b)`, so the optimizer output does not round trip through SQLGlot itself. DuckDB then refuses the output outright, since chained comparisons are not valid there.

`optimize()` carries it through as well:

```python
from sqlglot import parse_one
from sqlglot.optimizer import optimize
print(optimize(parse_one("SELECT c = NOT (a = b) FROM t"),
               schema={"t": {"a": "int", "b": "int", "c": "boolean"}}).sql())
# SELECT "t"."c" = "t"."a" <> "t"."b" AS "_col_0" FROM "t" AS "t"
```

The same shape shows up under arithmetic and string operators: `1 - NOT (b = b)` becomes `1 - b <> b`, and `2 || NOT (b = 2)` becomes `2 || b <> 2`.

**Official Documentation**

PostgreSQL operator precedence, which does not allow chained comparisons: https://www.postgresql.org/docs/current/sql-syntax-lexical.html#SQL-PRECEDENCE
