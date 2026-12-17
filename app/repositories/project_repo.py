from app.repositories.connection import execute, fetch_all, fetch_one


def list_projects(status="all", query=""):
    sql = ("SELECT p.id, p.project_code, p.name, p.description, p.status,"
           " (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id) AS task_count,"
           " (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.status <> 'Completed') AS open_count"
           " FROM projects p WHERE 1=1")
    params = []
    if status in ("Active", "Closed"):
        sql += " AND p.status = %s"
        params.append(status)
    if query:
        sql += " AND (p.name LIKE %s OR p.project_code LIKE %s)"
        params += [f"%{query}%", f"%{query}%"]
    return fetch_all(sql + " ORDER BY p.project_code", tuple(params))


def get(project_id):
    return fetch_one("SELECT id, project_code, name, description, status FROM projects WHERE id = %s", (project_id,))


def code_exists(code, exclude_id=None):
    return fetch_one("SELECT id FROM projects WHERE project_code = %s AND id <> %s", (code, exclude_id or 0)) is not None


def create(d):
    return execute("INSERT INTO projects (project_code, name, description) VALUES (%s,%s,%s)",
                   (d["project_code"], d["name"], d["description"]))[0]


def update(project_id, d):
    execute("UPDATE projects SET project_code=%s, name=%s, description=%s WHERE id=%s",
            (d["project_code"], d["name"], d["description"], project_id))


def set_status(project_id, status):
    execute("UPDATE projects SET status=%s WHERE id=%s", (status, project_id))
