& {
    $ErrorActionPreference = 'Stop'
    Add-Type -AssemblyName System.Drawing
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Windows.Forms.DataVisualization
    $p = [System.IO.Ports.SerialPort]::new('COM6',115200)
    $f = $null
    try {
        if ([System.IO.Ports.SerialPort]::GetPortNames() -notcontains 'COM6') {
            throw 'COM6 tapilmadi. USB kabelini ve Device Manager > Ports bolmesini yoxla.'
        }
        try { $p.Open() } catch {
            throw "COM6 acilmadi. Serial Monitor, Serial Plotter ve ya COM6-ni oxuyan Python testini bagla. $($_.Exception.Message)"
        }
        $f = New-Object System.Windows.Forms.Form
        $f.Text = 'HomeSound | COM6 | 115200 baud | INMP441'
        $f.Width = 1000
        $f.Height = 570
        $f.StartPosition = 'CenterScreen'
        $c = New-Object System.Windows.Forms.DataVisualization.Charting.Chart
        $c.Dock = 'Fill'
        $f.Controls.Add($c)
        $a = $c.ChartAreas.Add('Audio')
        $a.AxisY.Minimum = 0
        $a.AxisX.Minimum = 1
        $a.AxisX.Maximum = 200
        $a.AxisX.LabelStyle.Enabled = $false
        $a.AxisX.MajorGrid.LineColor = [Drawing.Color]::WhiteSmoke
        $a.AxisY.MajorGrid.LineColor = [Drawing.Color]::Gainsboro
        $legend = $c.Legends.Add('Levels')
        $legend.Docking = 'Top'
        $legend.Alignment = 'Center'
        $title = $c.Titles.Add('COM6 | Siqnal gozlenilir...')
        $title.Text = 'COM6 | Siqnal gozlenilir...'
        $colors = @('RoyalBlue','DarkOrange','SeaGreen','MediumVioletRed')
        foreach ($key in 'Sol_RMS','Sag_RMS','Sol_Pik','Sag_Pik') {
            $s = $c.Series.Add($key)
            $s.ChartArea = 'Audio'
            $s.Legend = 'Levels'
            $s.IsXValueIndexed = $true
            $s.ChartType = 'Line'
            $s.Color = [Drawing.Color]::FromName($colors[($c.Series.Count-1)])
            $s.BorderWidth = 2
        }
        $f.Show()
        $f.Activate()
        $buf = ''
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $last = 0
        $errorLine = ''
        while ($f.Visible) {
            [System.Windows.Forms.Application]::DoEvents()
            if ($f.IsDisposed) { break }
            if (-not $p.IsOpen) { throw 'COM6 baglandi. USB kabelini yoxla.' }
            $rows = ($buf + $p.ReadExisting()) -split "\n"
            $buf = $rows[-1]
            if ($buf.Length -gt 1024) { $buf = '' }
            for ($n = 0; $n -lt ($rows.Count - 1); $n++) {
                $row = $rows[$n].Trim()
                if ($row -like 'ERROR I2S*') { $errorLine = $row }
                if ($row -match '^Sol_RMS:(\d+)\s+Sag_RMS:(\d+)\s+Sol_Pik:(\d+)\s+Sag_Pik:(\d+)$') {
                    $values = $Matches
                    $last = $clock.ElapsedMilliseconds
                    $errorLine = ''
                    $title.Text = 'CANLI   |   ' + ($row -replace '\s+', '       ')
                    for ($i = 0; $i -lt 4; $i++) {
                        $pts = $c.Series[$i].Points
                        [void]$pts.AddY([double]$values[($i + 1)])
                        if ($pts.Count -gt 200) { $pts.RemoveAt(0) }
                    }
                }
            }
            if ($errorLine) { $title.Text = $errorLine }
            elseif (($clock.ElapsedMilliseconds - $last) -gt 3500) {
                $title.Text = 'COM6 | Melumat yoxdur. HomeSound_Plotter ve 115200 baud ayarini yoxla.'
            }
            Start-Sleep -Milliseconds 30
        }
    } finally {
        $p.Dispose()
        if ($null -ne $f) { $f.Dispose() }
    }
}
