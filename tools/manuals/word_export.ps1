# Open each manual in Microsoft Word, update the table of contents and the
# figure numbers, save it and export a PDF next to it (Windows + Word).
#   powershell -File tools\manuals\word_export.ps1 docs\manuales\Manual_X.docx [...]
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Files)

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    foreach ($file in $Files) {
        $path = (Resolve-Path $file).Path
        $doc = $word.Documents.Open($path)
        $doc.Fields.Update() | Out-Null
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() | Out-Null }
        $doc.Save()
        $pdf = [System.IO.Path]::ChangeExtension($path, ".pdf")
        $doc.ExportAsFixedFormat($pdf, 17)  # 17 = wdExportFormatPDF
        Write-Output ("{0}: {1} pages -> {2}" -f (Split-Path $path -Leaf), $doc.ComputeStatistics(2), $pdf)
        $doc.Close()
    }
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
