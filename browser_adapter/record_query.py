# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fixed operations on visible record content, evaluated in the document's isolated world."""

QUERY = r"""
        const numeric = value => {
            const text = String(value ?? '').trim().replace(/−/g, '-').replace(/(\[\d+\])+$/, '');
            const match = text.match(/^([$€£¥￥])?\s*([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(%?)$/);
            if (!match || (match[1] && match[3])) return null;
            const number = Number(match[2].replaceAll(',', ''));
            if (!Number.isFinite(number) || Math.abs(number) > Number.MAX_SAFE_INTEGER) return null;
            return {number, unit:match[1] || match[3]};
        };
        const field = (row, key) => {
            if (typeof key === 'number') return (row.cells || row.fields)[key] ?? null;
            if (key === 'text') return row.fields.join(' ');
            if (key === 'title') return row.title || row.fields[0] || null;
            if (key === 'status') return row.status || null;
            if (key === 'price') {
                const found = row.fields.join(' ').match(/[$€£¥￥]\s*\d[\d,]*(?:\s*\.\s*\d+)?/g) || [];
                return found.length === 1 ? found[0].replace(/\s/g,'') : null;
            }
            const values = row.fields.filter(v => numeric(v));
            return values.length === 1 ? values[0] : null;
        };
        const test = (row, rule) => {
            const raw = field(row, rule.field);
            if (raw == null) return false;
            const v = rule.value;
            if (rule.op === 'contains') return raw.toLowerCase().includes(String(v).toLowerCase());
            if (rule.op === 'eq' && typeof v === 'string') return raw === v;
            if (rule.op === 'ne' && typeof v === 'string') return raw !== v;
            const n = numeric(raw)?.number;
            if (n == null || typeof v !== 'number') return false;
            return {eq:n===v, ne:n!==v, lt:n<v, gt:n>v, lte:n<=v, gte:n>=v}[rule.op];
        };
        const semantic = new Set(['title', 'text', 'price', 'status', 'number']);
        const normalize = name => name.trim().replace(/\s+/g, ' ').toLowerCase();
        const named = q => q && ['filter','min','max','return','count'].some(k => Object.hasOwn(q,k));
        const scopeQuery = q => {
            if (!named(q) || q.table != null || q.kind) return q;
            const names = [...Object.keys(q.filter || {}), ...(q.return || []), q.min, q.max];
            if (!names.some(n => n && !semantic.has(n))) return q;
            return document.querySelectorAll('table,[role=table],[role=grid]').length === 1 ? {...q, table:0} : q;
        };
        const compile = (q, header) => {
            const labels = (header || []).map(normalize);
            const resolve = key => {
                if (q.table == null) return semantic.has(key) ? key : null;
                const label = normalize(key);
                const index = labels.indexOf(label);
                return label && index >= 0 && index < 64 && index === labels.lastIndexOf(label) ? index : null;
            };
            const ops = new Map([['=','eq'],['!=','ne'],['>','gt'],['>=','gte'],['<','lt'],['<=','lte'],
                                 ['contains','contains']]);
            const where = Object.entries(q.filter || {}).map(([key, condition]) => {
                const [[op, value]] = Object.entries(condition);
                return {field:resolve(key), op:ops.get(op), value};
            });
            const select = q.return?.map(resolve);
            const key = q.min ?? q.max;
            const sort = key == null ? null : {field:resolve(key), direction:q.min ? 'asc' : 'desc'};
            if (where.some(rule => rule.field == null || !rule.op) || select?.includes(null) ||
                (sort && sort.field == null)) return null;
            const fallback = sort ? 1 : (q.count && !select ? 0 : undefined);
            return {table:q.table, kind:q.kind, where, select, sort, limit:q.limit ?? fallback};
        };
        const calculate = (list, q) => {
            const scoped = list.filter(r => (!q.kind || q.kind === r.kind) &&
                (q.table == null || q.table === r.table));
            const header = scoped.find(r => r.header)?.cells;
            const data = scoped.filter(r => !r.header);
            const byName = named(q);
            if (byName) {
                q = compile(q, header);
                if (!q) return {stats:{error:'unknown_or_ambiguous_field', columns:header}, selected:[]};
            }
            let hits = data.filter(r => (q.where || []).every(rule => test(r, rule)));
            const stats = {inspected:data.length, count:hits.length};
            if (byName && q.sort) {
                hits = hits.filter(row => numeric(field(row, q.sort.field)));
                stats.skipped = stats.count - hits.length;
                stats.count = hits.length;
            }
            if (q.table != null && header) stats.columns = header;
            if (q.aggregate) {
                const {field:key, op} = q.aggregate;
                const parsed = hits.map(row => numeric(field(row, key))).filter(Boolean);
                const units = new Set(parsed.map(p => p.unit));
                const ns = parsed.map(p => p.number);
                const sum = ns.reduce((a,b) => a+b, 0);
                const result = ns.length && units.size === 1 ?
                    {sum, mean:sum/ns.length, min:Math.min(...ns), max:Math.max(...ns)}[op] : null;
                stats.aggregate = {op, field:key, result, valid:ns.length, units:[...units]};
            }
            if (q.sort) {
                const value = row => numeric(field(row,q.sort.field))?.number;
                const sign = q.sort.direction === 'desc' ? -1 : 1;
                const units = new Set(hits.map(r => numeric(field(r,q.sort.field))?.unit).filter(u => u != null));
                if (units.size > 1) return {stats:{...stats, error:'mixed_units'}, selected:[]};
                hits.sort((a,b) => {
                    const x = value(a), y = value(b);
                    return x == null || y == null ? Number(x == null) - Number(y == null) : sign*(x-y);
                });
            }
            const selected = hits.slice(0, q.limit ?? hits.length).map(row => ({
                id:row.id, kind:row.kind,
                fields:q.select ? q.select.map(key => field(row,key)) : (row.cells || row.fields)
            }));
            return {stats, selected};
        };
"""
