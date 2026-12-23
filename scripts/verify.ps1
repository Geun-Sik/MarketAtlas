$ErrorActionPreference='Stop'
$base='http://localhost:8095'
$health=Invoke-RestMethod "$base/api/health"
if($health.published -lt 1){throw 'No published snapshot'}
$sn=@(Invoke-RestMethod "$base/api/snapshots")[0]
$all=Invoke-RestMethod "$base/api/overview"
if([long]$sn.source_rows -ne ([long]$sn.loaded_rows+[long]$sn.missing_key+[long]$sn.duplicate_rows)){throw 'Raw reconciliation failed'}
if([long]$all.totals.stores -ne [long]$sn.loaded_rows){throw 'API total differs from snapshot'}
if([long]$all.totals.geocoded -ne ([long]$sn.loaded_rows-[long]$sn.invalid_coords)){throw 'Geometry count mismatch'}
$p=$all.provinces | Select-Object -First 1
$filtered=Invoke-RestMethod "$base/api/overview?province=$($p.code)"
if([long]$filtered.totals.stores -ne [long]$p.stores){throw 'Province filter mismatch'}
$grid=Invoke-RestMethod "$base/api/grid?west=124&south=33&east=132&north=39&zoom=7"
if([long]($grid.cells | Measure-Object -Property stores -Sum).Sum -ne [long]$all.totals.geocoded){throw 'Grid count mismatch'}
[PSCustomObject]@{snapshot=$sn.snapshot_date;raw=$sn.source_rows;loaded=$sn.loaded_rows;missing=$sn.missing_key;duplicates=$sn.duplicate_rows;geocoded=$all.totals.geocoded;districts=$all.totals.districts;provinces=$all.provinces.Count;category_count=$all.categories.Count;grid_cells=$grid.cells.Count;filtered_province=$p.name;filtered_count=$filtered.totals.stores;status='PASS'}|ConvertTo-Json