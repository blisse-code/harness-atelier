"""SQLite knowledge graph: nodes, first-class edges with provenance, and an FTS5 text index.
The store is rebuilt from the records (.harness/ontology.sqlite is gitignored); the records stay the truth."""
import json
import os
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS nodes (
  id TEXT PRIMARY KEY, type TEXT NOT NULL, label TEXT, text TEXT, props TEXT,
  source_uri TEXT, source_file TEXT, hash TEXT, created_by TEXT, session_id TEXT, generated_at TEXT);
CREATE TABLE IF NOT EXISTS edges (
  id TEXT PRIMARY KEY, subject TEXT NOT NULL, predicate TEXT NOT NULL, object TEXT NOT NULL,
  source_uri TEXT, source_file TEXT, created_by TEXT, session_id TEXT, timestamp TEXT,
  confidence REAL, evidence_ids TEXT);
CREATE INDEX IF NOT EXISTS edges_s ON edges(subject, predicate);
CREATE INDEX IF NOT EXISTS edges_o ON edges(object, predicate);
CREATE INDEX IF NOT EXISTS nodes_file ON nodes(source_file);
CREATE TABLE IF NOT EXISTS files (source_file TEXT PRIMARY KEY, mtime REAL, ingested_at TEXT);
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


VERSION = 2  # bump when the schema or the FTS tokenizer changes: the store is dropped and rebuilt from the records


class KG:
    def __init__(self, path):
        d = os.path.dirname(path)
        if d and path != ":memory:":
            os.makedirs(d, exist_ok=True)
        self.root = os.path.dirname(os.path.dirname(os.path.abspath(path))) if path != ":memory:" else ""
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        if self.db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
            for t in ("nodes", "edges", "files", "nodes_fts"):
                self.db.execute("DROP TABLE IF EXISTS %s" % t)
            self.db.execute("PRAGMA user_version=%d" % VERSION)
        self.db.executescript(SCHEMA)
        try:  # porter: 'reviewers' finds 'reviewer'
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(id UNINDEXED, text, tokenize='porter unicode61')")
            self.fts = True
        except sqlite3.OperationalError:  # shortcut: no FTS5 in this SQLite build, search falls back to LIKE
            self.fts = False

    def close(self):
        self.db.commit()
        self.db.close()

    def file_mtime(self, source_file):
        r = self.db.execute("SELECT mtime FROM files WHERE source_file=?", (source_file,)).fetchone()
        return r[0] if r else None

    def replace_file(self, source_file, nodes, edges, agent="agent:claude", session="", mtime=None):
        """Swap every node and edge that came from `source_file` for the new set, stamped with PROV metadata."""
        ts = now()
        c = self.db
        c.execute("INSERT OR REPLACE INTO files VALUES (?,?,?)", (source_file, mtime, ts))
        ids = [r[0] for r in c.execute("SELECT id FROM nodes WHERE source_file=?", (source_file,))]
        if self.fts and ids:
            c.executemany("DELETE FROM nodes_fts WHERE id=?", [(i,) for i in ids])
        c.execute("DELETE FROM nodes WHERE source_file=?", (source_file,))
        c.execute("DELETE FROM edges WHERE source_file=?", (source_file,))
        for n in nodes:
            c.execute("INSERT OR REPLACE INTO nodes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (n["id"], n["type"], n.get("label", ""), n.get("text", ""), json.dumps(n.get("props", {})),
                       n.get("source_uri", ""), source_file, n.get("hash", ""), agent, session, ts))
            if self.fts:
                c.execute("INSERT INTO nodes_fts VALUES (?,?)", (n["id"], (n.get("label", "") + " " + n.get("text", "")).strip()))
        for e in edges:
            eid = "edge:%s-%s-%s" % (e["subject"], e["predicate"], e["object"])
            c.execute("INSERT OR REPLACE INTO edges VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      (eid, e["subject"], e["predicate"], e["object"], e.get("source_uri", ""), source_file, agent, session, ts,
                       e.get("confidence", 1.0), json.dumps(e.get("evidence_ids", []))))
        c.commit()

    def node(self, nid):
        r = self.db.execute("SELECT * FROM nodes WHERE id=?", (nid,)).fetchone()
        return self._n(r) if r else None

    @staticmethod
    def _n(r):
        d = dict(r)
        d["props"] = json.loads(d.get("props") or "{}")
        return d

    def nodes(self, type_=None, source_file=None):
        q, a = "SELECT * FROM nodes WHERE 1=1", []
        if type_:
            q += " AND type=?"; a.append(type_)
        if source_file:
            q += " AND source_file=?"; a.append(source_file)
        return [self._n(r) for r in self.db.execute(q, a)]

    def edges(self, subject=None, predicate=None, obj=None):
        q, a = "SELECT * FROM edges WHERE 1=1", []
        for col, v in (("subject", subject), ("predicate", predicate), ("object", obj)):
            if v:
                q += " AND %s=?" % col; a.append(v)
        out = []
        for r in self.db.execute(q, a):
            d = dict(r)
            d["evidence_ids"] = json.loads(d.get("evidence_ids") or "[]")
            out.append(d)
        return out

    def search(self, text, limit=10):
        """Node ids matching `text`: FTS5 rank, or LIKE when FTS5 is missing."""
        if self.fts:
            q = " OR ".join('"%s"' % w.replace('"', "") for w in text.split() if w.strip())
            if not q:
                return []
            return [r[0] for r in self.db.execute("SELECT id FROM nodes_fts WHERE nodes_fts MATCH ? ORDER BY rank LIMIT ?", (q, limit))]
        return [r[0] for r in self.db.execute("SELECT id FROM nodes WHERE text LIKE ? LIMIT ?", ("%" + text + "%", limit))]

    def df(self, word):
        """How many nodes contain `word` (FTS, so stemmed); 0 without FTS5."""
        if not self.fts or not word.replace('"', ""):
            return 0
        return self.db.execute("SELECT count(*) FROM nodes_fts WHERE nodes_fts MATCH ?", ('"%s"' % word.replace('"', ""),)).fetchone()[0]

    def total(self):
        return self.db.execute("SELECT count(*) FROM nodes").fetchone()[0]

    def about(self, concepts):
        """{node id: set(concepts)} for nodes tagged `about` any of `concepts`."""
        out = {}
        cs = list(concepts)
        for i in range(0, len(cs), 500):
            q = "SELECT subject, object FROM edges WHERE predicate='about' AND object IN (%s)" % ",".join("?" * len(cs[i:i + 500]))
            for s, o in self.db.execute(q, cs[i:i + 500]):
                out.setdefault(s, set()).add(o)
        return out

    def concept_df(self):
        return dict(self.db.execute("SELECT object, count(*) FROM edges WHERE predicate='about' GROUP BY object").fetchall())

    def files(self):
        return [r[0] for r in self.db.execute("SELECT source_file FROM files")]

    def drop_file(self, source_file):
        self.replace_file(source_file, [], [])
        self.db.execute("DELETE FROM files WHERE source_file=?", (source_file,))
        self.db.commit()

    def neighbours(self, nid, hops=1):
        """Edges within `hops` of a node, either direction."""
        seen, frontier, out = {nid}, {nid}, []
        for _ in range(hops):
            nxt = set()
            for n in frontier:
                for e in self.edges(subject=n) + self.edges(obj=n):
                    out.append(e)
                    for m in (e["subject"], e["object"]):
                        if m not in seen:
                            seen.add(m); nxt.add(m)
            frontier = nxt
        return out

    def counts(self):
        return {"nodes": self.db.execute("SELECT count(*) FROM nodes").fetchone()[0],
                "edges": self.db.execute("SELECT count(*) FROM edges").fetchone()[0],
                "by_type": dict(self.db.execute("SELECT type, count(*) FROM nodes GROUP BY type").fetchall()),
                "by_predicate": dict(self.db.execute("SELECT predicate, count(*) FROM edges GROUP BY predicate").fetchall())}
