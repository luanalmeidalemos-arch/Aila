"""Normaliza resultados MCP do Obsidian antes de entrarem no contexto."""

import copy
import json
from collections import OrderedDict


_COLLECTION_KEYS = ("results", "matches", "hits", "items", "notes", "files", "data")
_FILE_KEYS = ("filename", "file", "path", "source", "note")
_SNIPPET_KEYS = ("context", "snippet", "excerpt", "text", "content")


def _get(value, key, default=None):
    if isinstance(value, dict):
        return value.get(key, default)
    return getattr(value, key, default)


def limitar_argumento_context_length(arguments, max_chars=160):
    """Retorna args em cópia e limita contextLength quando informado."""
    result = dict(arguments or {})
    value = result.get("contextLength")
    if value is not None:
        try:
            result["contextLength"] = min(max(0, int(value)), max(0, int(max_chars)))
        except (TypeError, ValueError):
            pass
    return result


def _file_key(row):
    return next((key for key in _FILE_KEYS if row.get(key) is not None), None)


def _find_file_rows(value):
    """Localiza registros agrupados por arquivo ou uma lista plana de matches."""
    if isinstance(value, list):
        rows = [row for row in value if isinstance(row, dict)]
        if rows and any(_file_key(row) or isinstance(row.get("matches"), list) for row in rows):
            return rows
        return None
    if isinstance(value, dict):
        for key in _COLLECTION_KEYS:
            if key in value:
                found = _find_file_rows(value[key])
                if found is not None:
                    return found
        for nested in value.values():
            found = _find_file_rows(nested)
            if found is not None:
                return found
    return None


def _truncate_match(match, context_chars):
    if isinstance(match, str):
        if len(match) <= context_chars:
            return match
        return match[:max(0, context_chars - 3)].rstrip() + "..."
    if not isinstance(match, dict):
        return match
    result = copy.deepcopy(match)
    for key in _SNIPPET_KEYS:
        value = result.get(key)
        if isinstance(value, str) and len(value) > context_chars:
            result[key] = value[:max(0, context_chars - 3)].rstrip() + "..."
    return result


def _group_and_limit(rows, max_files, max_matches_per_file, context_chars):
    groups = OrderedDict()
    total_files_seen = OrderedDict()
    total_matches = 0

    for index, row in enumerate(rows):
        key_name = _file_key(row)
        file_value = row.get(key_name) if key_name else f"(registro {index + 1})"
        file_key = str(file_value)
        total_files_seen.setdefault(file_key, None)
        nested = row.get("matches")
        matches = nested if isinstance(nested, list) else [row]
        total_matches += len(matches)

        if file_key not in groups:
            metadata = {k: copy.deepcopy(v) for k, v in row.items() if k != "matches"}
            if key_name is None:
                metadata["filename"] = file_value
            metadata["matches"] = []
            groups[file_key] = metadata
        group = groups[file_key]
        room = max(0, max_matches_per_file - len(group["matches"]))
        for match in matches[:room]:
            group["matches"].append(_truncate_match(match, context_chars))

    all_groups = list(groups.values())
    kept = all_groups[:max_files]
    kept_matches = sum(len(row.get("matches", [])) for row in kept)
    return kept, len(total_files_seen), total_matches, len(kept), kept_matches


def _warning(files_omitted, matches_omitted):
    return (
        f"[{files_omitted} arquivos e {matches_omitted} matches omitidos; "
        "refine a busca com termos mais específicos]"
    )


def _json_result(groups, files_omitted, matches_omitted):
    result = {"results": groups}
    if files_omitted or matches_omitted:
        result["aviso"] = _warning(files_omitted, matches_omitted)
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"), default=str)


def _fit_json(groups, files_omitted, matches_omitted, max_chars):
    groups = list(groups)
    while True:
        output = _json_result(groups, files_omitted, matches_omitted)
        if len(output) <= max_chars or not groups:
            break
        removed = groups.pop()
        files_omitted += 1
        matches_omitted += len(removed.get("matches", []))

    if len(output) <= max_chars:
        return output

    # Limites configurados abaixo do tamanho do envelope: ainda devolve JSON
    # válido e preserva o aviso no espaço disponível.
    aviso = _warning(files_omitted, matches_omitted)
    for aviso_chars in range(len(aviso), 1, -1):
        minimal = json.dumps({"results": [], "aviso": aviso[:aviso_chars]}, ensure_ascii=False, separators=(",", ":"))
        if len(minimal) <= max_chars:
            return minimal
    return "{}" if max_chars >= 2 else ""


def _candidate_payloads(result):
    if isinstance(result, (dict, list)):
        for key in ("structuredContent", "structured_content"):
            if result.get(key) is not None:
                yield result[key]
        yield result
        return
    for key in ("structuredContent", "structured_content"):
        structured = _get(result, key)
        if structured is not None:
            yield structured
    content = _get(result, "content")
    if isinstance(content, list):
        for block in content:
            text = _get(block, "text")
            if isinstance(text, str):
                yield text
    if isinstance(result, str):
        yield result


def limitar_resultado_busca_obsidian(
    result,
    max_files=6,
    max_matches_per_file=2,
    context_chars=160,
    max_chars=6000,
):
    """Limita arquivos, matches por arquivo, contexto e tamanho total."""
    max_files = max(0, int(max_files))
    max_matches_per_file = max(0, int(max_matches_per_file))
    context_chars = max(0, int(context_chars))
    max_chars = max(2, int(max_chars))

    for candidate in _candidate_payloads(result):
        parsed = candidate
        if isinstance(candidate, str):
            try:
                parsed = json.loads(candidate)
            except (ValueError, TypeError):
                continue
        rows = _find_file_rows(parsed)
        if rows is None:
            continue
        groups, total_files, total_matches, kept_files, kept_matches = _group_and_limit(
            rows, max_files, max_matches_per_file, context_chars
        )
        return _fit_json(
            groups,
            max(0, total_files - kept_files),
            max(0, total_matches - kept_matches),
            max_chars,
        )

    raw = next((candidate for candidate in _candidate_payloads(result) if isinstance(candidate, str)), None)
    if raw is None:
        raw = json.dumps(result, ensure_ascii=False, default=str)
    if len(raw) <= max_chars:
        return raw
    marker = "\n\n[texto truncado; refine a busca com termos mais específicos]"
    prefix_chars = max(0, max_chars - len(marker))
    return raw[:prefix_chars] + marker[:max_chars - prefix_chars]
