const AUDIT_TAB = 'Audit_Log';

function doGet(e) {
  try {
    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sheet = getOrCreateSheet_(ss);
    const values = sheet.getDataRange().getDisplayValues();
    if (values.length < 2) return json_({ ok: true, rows: [] });
    const headers = values.shift().map(normalizeHeader_);
    const rows = values.map(row => {
      const obj = {};
      headers.forEach((header, i) => obj[header] = row[i] || '');
      return obj;
    }).filter(row => row['media_url']);
    return json_({ ok: true, rows: rows });
  } catch (error) {
    return json_({ ok: false, error: error.message });
  }
}

function doPost(e) {
  const lock = LockService.getScriptLock();
  try {
    lock.waitLock(10000);
    let body;
    try { body = JSON.parse(e.postData.contents); }
    catch (_) { return json_({ ok: false, error: 'Invalid JSON' }); }

    const items = Array.isArray(body.items) ? body.items : (body.item ? [body.item] : []);
    if (!items.length) return json_({ ok: false, error: 'No items provided' });

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    const sheet = getOrCreateSheet_(ss);
    const headers = ['Media URL','Site URL','Media ID','WP Admin Link','Filename','Width','Height','Upload Date','Alt Text','Caption','Camera','Copyright','Credit','Software','Status','Suggested Rule','Source Match','Reason','Raw Notes','Page/Location URL','TinEye Status','TinEye Match Count','TinEye Evidence URL','TinEye Summary','Lens Status','Lens Match Count','Lens Evidence URL','Lens Summary','Lens Copyright Response','Blocker Type','Blocker Reason','Human Action Required','Screenshot URL','Search Attempted At','Evidence Reviewed','Last Updated'];
    ensureHeaders_(sheet, headers);

    const values = sheet.getDataRange().getDisplayValues();
    const headerRow = values.length ? values[0] : headers;
    const mediaUrlCol = headerRow.indexOf('Media URL');
    if (mediaUrlCol < 0) throw new Error('Audit_Log is missing the Media URL column');
    const urlToRow = new Map();
    for (let r = 1; r < values.length; r++) {
      const key = String(values[r][mediaUrlCol] || '').trim();
      if (key) urlToRow.set(key, r + 1);
    }

    let updated = 0, appended = 0;
    items.forEach(item => {
      const meta = item.image_meta || {};
      const row = [
        item.media_url || '', item.site_url || '', item.media_id || '', item.wp_admin_link || '', item.filename || '',
        item.width || '', item.height || '', item.upload_date || '', item.alt_text || '', item.caption || '',
        meta.camera || '', meta.copyright || '', meta.credit || '', meta.software || '',
        item.status || 'In Progress', item.suggested_rule || '', item.source_match || '', item.reason || '', item.raw_notes || '', item.page_location_url || '',
        item.tineye_status || '', item.tineye_match_count || '', item.tineye_evidence_url || '', item.tineye_summary || '', item.lens_status || '', item.lens_match_count || '', item.lens_evidence_url || '', item.lens_summary || '', item.lens_copyright_response || '', item.blocker_type || '', item.blocker_reason || '', item.human_action_required ? 'Yes' : 'No', item.screenshot_url || '', item.search_attempted_at || '', item.evidence_reviewed ? 'Yes' : 'No', new Date()
      ];
      const rowNumber = urlToRow.get(String(item.media_url || '').trim());
      if (rowNumber) {
        sheet.getRange(rowNumber, 1, 1, headers.length).setValues([row]);
        updated++;
      } else {
        sheet.appendRow(row);
        urlToRow.set(String(item.media_url || '').trim(), sheet.getLastRow());
        appended++;
      }
    });
    return json_({ ok: true, appended: appended, updated: updated });
  } catch (error) {
    return json_({ ok: false, error: error.message });
  } finally {
    lock.releaseLock();
  }
}

function getOrCreateSheet_(ss) {
  let sheet = ss.getSheetByName(AUDIT_TAB);
  if (!sheet) sheet = ss.insertSheet(AUDIT_TAB);
  return sheet;
}

function ensureHeaders_(sheet, headers) {
  sheet.getRange(1, 1, 1, headers.length).setValues([headers]);
  sheet.setFrozenRows(1);
  sheet.getRange(1, 1, 1, headers.length)
    .setBackground('#1e293b')
    .setFontColor('#ffffff')
    .setFontWeight('bold');
}

function normalizeHeader_(header) {
  return String(header || '').trim().toLowerCase()
    .replace(/media url/, 'media url').replace(/site url/, 'site url')
    .replace(/ /g, '_');
}

function json_(value) {
  return ContentService.createTextOutput(JSON.stringify(value)).setMimeType(ContentService.MimeType.JSON);
}
