"""Check on the standard user's desktop. Elevate only a short firewall operation.

Only validated numbers, a SID, a SHA-256 digest and canonical local IPv4 literals
are expanded into PowerShell commands. No filename or other user-entered text is
passed to the elevated shell. No Windows script policy changes are made.
"""
import ctypes
from ctypes import wintypes
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import sys

PHONE_PORTS = range(8765,8775)
_NETWORKS = tuple(map(ipaddress.ip_network,('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')))

# The ordinary caller also verifies the actual active policy after a change.
_PS = r"""
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$stage=31
try {
    $env:PSModulePath = Join-Path $PSHOME 'Modules'
    $exe = (Get-Process -Id $appPid).Path
    if (!$exe -or [IO.Path]::GetFileName($exe) -notmatch '^python(w)?([0-9.]+)?[.]exe$') { exit 23 }
    $stage=32
    $owner=Get-CimInstance -ClassName Win32_Process -Filter ('ProcessId=' + $appPid)
    $sid=(Invoke-CimMethod -InputObject $owner -MethodName GetOwnerSid).Sid
    if (!$sid -or $sid -notmatch '^S-1-[0-9-]+$') { exit 23 }
    $base='HomeSound-Auto3-' + $sid + '-'
    $group='HomeSound WiFi Auto v3'
    $index=0
    $prefix=0
    $digest='0'*64
    if (!$remove) {
        $stage=33
        $adapter=@(Get-NetIPAddress -AddressFamily IPv4 -IPAddress $ip | Where-Object { $_.AddressState -eq 'Preferred' })
        if ($adapter.Count -ne 1) { exit 20 }
        $nic=$adapter[0]
        $alias=$nic.InterfaceAlias
        if (!$alias -or [Management.Automation.WildcardPattern]::ContainsWildcardCharacters($alias)) { exit 20 }
        $index=[int]$nic.InterfaceIndex
        $prefix=[int]$nic.PrefixLength
        $stage=34
        $profiles=@(Get-NetConnectionProfile -InterfaceIndex $index)
        if ($profiles.Count -ne 1 -or $profiles[0].NetworkCategory -ne 'Private') { exit 21 }
        $min=if ($ip.StartsWith('10.')) { 8 } elseif ($ip.StartsWith('172.')) { 12 } else { 16 }
        if ($prefix -lt $min -or $prefix -gt 30) { exit 20 }
        $stage=35
        $policy=Get-NetFirewallProfile -Name Private -PolicyStore ActiveStore
        if ([string]$policy.Enabled -eq 'False') { exit 22 }
        if ([string]$policy.AllowInboundRules -eq 'False' -or [string]$policy.AllowLocalFirewallRules -eq 'False') { exit 25 }
        $stage=38
        # Firewall descriptions must not contain a pipe. Persist only a hex fingerprint.
        $raw=[Text.Encoding]::UTF8.GetBytes((@('v3.1',$exe,$index,$alias,$ip,$prefix,$phonePort) -join [char]0))
        $sha=[Security.Cryptography.SHA256]::Create()
        try { $digest=[BitConverter]::ToString($sha.ComputeHash($raw)).Replace('-','') }
        finally { $sha.Dispose() }
        if ($digest -notmatch '^[A-F0-9]{64}$') { exit 38 }
    }
    $stage=36
    $owned=@(Get-NetFirewallRule -PolicyStore PersistentStore -ErrorAction Stop | Where-Object {
        $_.Name -eq ($base+'Phone') -or $_.Name -eq ($base+'Audio')
    })
    $wanted=@('Phone')
    if ($wantUdp -or $remove) { $wanted+='Audio' }
    $needed=''
    foreach ($kind in $wanted) {
        $name=$base+$kind
        $old=@($owned | Where-Object { $_.Name -eq $name })
        if ($old.Count -gt 1 -or ($old.Count -and $old[0].Group -ne $group)) { exit 26 }
        if ($remove) {
            if ($old.Count) { $needed+=$kind.Substring(0,1) }
            continue
        }
        if ($old.Count -and ($old[0].Enabled -ne 'True' -or $old[0].Action -ne 'Allow')) { exit 26 }
        if (!$old.Count -or $old[0].Description -ne $digest) {
            $needed+=$kind.Substring(0,1)
            continue
        }
        $stage=if ($kind -eq 'Audio') { 42 } else { 41 }
        $active=@(Get-NetFirewallRule -Name $name -PolicyStore ActiveStore -ErrorAction SilentlyContinue)
        if ($active.Count -ne 1 -or $active[0].Enabled -ne 'True' -or $active[0].Action -ne 'Allow' -or
            $active[0].Direction -ne 'Inbound' -or $active[0].Profile -ne 'Private' -or
            $active[0].Group -ne $group -or $active[0].Description -ne $digest) { exit 26 }
    }
    if ($needed) {
        Write-Output (@($sid,$index,$prefix,$digest,$needed) -join ',')
        exit 10
    }
    if (!$remove) {
        $stage=43
        $deny=@(Get-NetFirewallApplicationFilter -PolicyStore ActiveStore -Program $exe -ErrorAction SilentlyContinue |
            Get-NetFirewallRule -PolicyStore ActiveStore -ErrorAction SilentlyContinue | Where-Object {
                $_.Direction -eq 'Inbound' -and $_.Enabled -eq 'True' -and $_.Action -eq 'Block' -and
                ([string]$_.Profile -match 'Private|Any')
            })
        if ($deny.Count) { exit 27 }
    }
    exit 0
} catch {
    exit ($stage*100000+([int]$_.Exception.HResult -band 65535))
}
"""

# Executed in the standard user's powershell.exe. The nested request is short
# and visible in the UAC dialog. The elevated child never reads a script file.
_PROMPT = r"""
$ErrorActionPreference='Stop'
try {
    $env:PSModulePath=Join-Path $PSHOME 'Modules'
    $command=@'
__FIXED_COMMAND__
'@
    $arguments='-NoLogo -NoProfile -NonInteractive -Command '+[char]34+$command+[char]34
    $process=Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -WorkingDirectory $PSHOME -ArgumentList $arguments -Verb RunAs -PassThru -Wait -ErrorAction Stop
    if ($null -eq $process.ExitCode) { exit 45 }
    exit $process.ExitCode
} catch {
    $e=$_.Exception.GetBaseException()
    $err=([int]$e.HResult -band 65535)
    if ($e -is [ComponentModel.Win32Exception]) { $err=$e.NativeErrorCode }
    if ($err -eq 1223) { exit 24 }
    exit (4400000+$err)
}
"""

# No loading code from a user-writable file in the administrator process.
# Recheck adapter, profile and Python before adding or refreshing narrow rules.
_PREPARE = r"""
$stage=31
$exe=(Get-Process -Id @PID@).Path
if([IO.Path]::GetFileName($exe) -notmatch '^python(w)?([0-9.]+)?[.]exe$'){exit 23}
$stage=33
$ip='@IP@'
$nic=Get-NetIPAddress -InterfaceIndex @INDEX@ -IPAddress $ip
if($nic.PrefixLength -ne @PREFIX@ -or [Management.Automation.WildcardPattern]::ContainsWildcardCharacters($nic.InterfaceAlias)){exit 20}
$stage=34
if((Get-NetConnectionProfile -InterfaceIndex @INDEX@).NetworkCategory -ne 'Private'){exit 21}
"""
_APPLY = r"""
if($old -and ($old.Enabled -ne 'True' -or $old.Action -ne 'Allow')){exit 26}
$p=@{Name=$name;Description='@HASH@';Program=$exe;InterfaceAlias=$nic.InterfaceAlias;RemoteAddress='@NETWORK@';Profile='Private';Action='Allow';Direction='Inbound';Enabled='True';EdgeTraversalPolicy='Block';PolicyStore='PersistentStore'}
if($k -eq 'Phone'){
$stage=39
$p.Protocol='TCP'
$p.LocalPort='@PORT@'
$p.LocalAddress=$ip
}
else{
$stage=40
$p.Protocol='UDP'
$p.LocalPort='4210'
$p.RemotePort='4211'
}
if($old){Set-NetFirewallRule @p | Out-Null}
else{New-NetFirewallRule @p -DisplayName ('HomeSound v3 - '+$k) -Group $g | Out-Null}
"""
_CHANGE = r"""
$ErrorActionPreference='Stop'
$env:PSModulePath=$PSHOME+'\Modules'
$stage=37
try{
@PREPARE@
$g='HomeSound WiFi Auto v3'
foreach($k in @KINDS@){
$name='HomeSound-Auto3-@SID@-'+$k
$old=Get-NetFirewallRule -Name $name -PolicyStore PersistentStore -ErrorAction SilentlyContinue
if($old -and $old.Group -ne $g){exit 26}
@ACTION@
}
exit 11
}
catch{exit ($stage*100000+([int]$_.Exception.HResult -band 65535))}
"""
_REMOVE="if($old){Remove-NetFirewallRule -Name $name -PolicyStore PersistentStore -Confirm:$false}"

_MESSAGES = {
    0: 'Windows Firewall qaydaları hazırdır.',
    11: 'Windows Firewall icazələri quruldu.',
    20: 'Aktiv şəbəkə ünvanı müəyyən edilmədi. SEBEKE.cmd ilə düzgün ünvanı seç.',
    21: 'Şəbəkə Private deyil. Firewall dəyişmədi. Etibarlı ev şəbəkəsində sına.',
    22: 'Windows Firewall bu profil üçün söndürülüb. Ayarlar dəyişmədi.',
    23: 'Windows Python prosesini təsdiqləmədi. Firewall dəyişmədi.',
    24: 'Administrator icazəsi verilmədi. Avtomatik icazə qurulmadı.',
    25: 'Sistem siyasəti yerli giriş qaydalarına icazə vermir.',
    26: 'HomeSound qaydası deaktivdir və ya aktiv siyasətdə təsdiqlənmədi. Windows Firewall-u yoxla.',
    27: 'Python üçün ayrıca bloklama qaydası var. Əlaqə alınmasa, Windows Firewall-da bu qaydanı yoxla.',
    28: 'Windows Firewall nəticəsi alınmadı.',
    30: 'Windows PowerShell açılmadı. Windows versiyasını və icazəni yoxla.',
    31: 'Python prosesini oxumaq alınmadı.',
    32: 'Windows istifadəçisi müəyyən edilmədi.',
    33: 'Şəbəkə adapteri müəyyən edilmədi.',
    34: 'Wi-Fi profilini oxumaq alınmadı.',
    35: 'Private profilinin qaydaları oxunmadı.',
    36: 'Yerli Firewall qaydaları oxunmadı.',
    37: 'Əvvəlki HomeSound qaydası yenilənmədi.',
    38: 'Firewall qaydasının təsviri hazırlanmadı.',
    39: 'Telefon üçün TCP qaydası yaradılmadı.',
    40: 'ESP üçün UDP 4210 qaydası yaradılmadı.',
    41: 'Telefonun TCP qaydası təsdiqlənmədi.',
    42: 'ESP-nin UDP qaydası təsdiqlənmədi.',
    43: 'Qaydalar yoxlandı. Əlavə bloklama qaydalarını oxumaq alınmadı.',
    44: 'Windows icazə pəncərəsi açılmadı.',
    45: 'Windows icazəsinin nəticəsini oxumaq alınmadı.',
    46: 'Windows Firewall yoxlaması vaxtında bitmədi.',
    47: 'PowerShell əmri tamamlanmadı.',
    48: 'Windows köməkçisi işə düşmədi.',
    49: 'Windows Firewall qaydaları təsdiqlənmədi.',
    50: 'Şəbəkə və qayda parametrləri təsdiqlənmədi.',
    51: 'Windows administrator əmri tamamlanmadı.',
    29: 'Administrator icazəsi üçün gözləmə vaxtı bitdi. HomeSound açılır.',
}

def _validate(ip,port):
    address=ipaddress.IPv4Address(ip)
    if not any(address in net for net in _NETWORKS):
        raise ValueError('Local IPv4 required')
    if type(port) is not int or port not in PHONE_PORTS:
        raise ValueError('Unexpected phone port')
    return address


def _inspect(ip,port,udp,remove):
    address=_validate(ip,port)
    boolean=lambda b: '$true' if b else '$false'
    return (f"$appPid={os.getpid()};$ip='{address}';$phonePort={port};"
            f'$wantUdp={boolean(udp)};$remove={boolean(remove)};' + _PS)


def _writer(ip,port,udp,remove,plan):
    address=_validate(ip,port)
    m=re.fullmatch(r'(S-1-(?:[0-9]{1,10}-){1,12}[0-9]{1,10}),([0-9]{1,9}),([0-9]{1,2}),([A-F0-9]{64}),(PA|P|A)',plan.strip())
    if not m:raise ValueError('Invalid Windows rule plan')
    sid,index,prefix,digest,want=m.groups()
    if not remove and not udp and 'A' in want:raise ValueError('Unrequested UDP')
    if not remove:
        network=ipaddress.IPv4Network((address,int(prefix)),strict=False)
        if int(index)==0 or network.prefixlen>30 or not any(network.subnet_of(n) for n in _NETWORKS):
            raise ValueError('Invalid network scope')
    kinds=','.join("'Phone'" if rule=='P' else "'Audio'" for rule in want)
    values={'PREPARE':'' if remove else _PREPARE, 'ACTION':_REMOVE if remove else _APPLY,
            'KINDS':kinds,'SID':sid,'PID':str(os.getpid()),'IP':str(address),'PORT':str(port),
            'INDEX':index,'PREFIX':prefix,'HASH':digest,'NETWORK':'' if remove else str(network)}
    cmd=_CHANGE
    for name,value in values.items(): cmd=cmd.replace('@'+name+'@',value)
    cmd='\n'.join(line for line in cmd.splitlines() if line.strip())
    if '"' in cmd or re.search('@[A-Z]+@',cmd) or len(cmd)>1970:
        raise ValueError('Unexpected administrator command')
    return cmd

def _powershell():
    getdir=ctypes.WinDLL('kernel32.dll',use_last_error=True).GetSystemDirectoryW
    getdir.argtypes=[wintypes.LPWSTR,wintypes.UINT]
    getdir.restype=wintypes.UINT
    buf=ctypes.create_unicode_buffer(32768)
    if not 0<getdir(buf,len(buf))<len(buf):raise OSError('System directory')
    return Path(buf.value)/'WindowsPowerShell'/'v1.0'/'powershell.exe'


def _invoke(exe,script,timeout):
    return subprocess.run([str(exe),'-NoLogo','-NoProfile','-NonInteractive','-Command',script],
                          cwd=exe.parent,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,timeout=timeout)


def _run(ip,port,udp,remove=False):
    exe=_powershell()
    script=_inspect(ip,port,udp,remove)
    first=_invoke(exe,script,30)
    if first.returncode!=10:return first.returncode
    try:
        plan=first.stdout.decode('ascii').strip()
        command=_writer(ip,port,udp,remove,plan)
    except (UnicodeError,ValueError):
        return 50
    if remove:
        print('Yalnız HomeSound v3 qaydaları silinəcək. Windows təsdiqini gözlə.',flush=True)
    else:
        which=f'TCP {port}' + (' və UDP 4210' if udp else '')
        print(f'Windows təsdiqi • yalnız Private • {which} • yerli şəbəkə',flush=True)
    try:
        result=_invoke(exe,_PROMPT.replace('__FIXED_COMMAND__',command),115)
    except subprocess.TimeoutExpired:
        return 29
    # Verify the installed rules independently. Do not prompt a second time.
    if result.returncode not in (0,11,45):
        return result.returncode if result.returncode!=1 else 51
    verify=_invoke(exe,script,30)
    if verify.returncode==10:return 49
    return verify.returncode or 11

def check(ip,port,udp,remove=False):
    if sys.platform!='win32':return ('Windows tələb olunur.',False) if remove else ('',True)
    try:
        code=_run(ip,port,udp,remove)
    except subprocess.TimeoutExpired:
        code=46
    except OSError as exc:
        code=4800000+((getattr(exc,'winerror',None) or exc.errno or 0) & 65535)
    except (ValueError,subprocess.SubprocessError,AttributeError):
        code=48
    if remove and code in (0,11):
        return ('HomeSound v3 qaydaları silindi.' if code==11 else 'Silinəcək HomeSound v3 qaydası yoxdur.'),True
    if code in (0,11):return _MESSAGES[code],True
    stage,detail=divmod(code,100000)
    if not 31<=stage<=49:
        stage,detail=(code,None) if code in _MESSAGES else (47,code)
    token=f'HS-{stage}' + (f'-{detail}' if detail is not None else '')
    return f'{token} · {_MESSAGES[stage]}',False
