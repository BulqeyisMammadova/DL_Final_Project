"""Firewall setup with fake Windows results. No real changes, prompts or network."""
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import win_access as access


IP='10.20.32.42'
SID='S-1-5-21-1234567890-1234567890-1234567890-1001'
TAG='B'*64
PLAN=f'{SID},13,22,{TAG},PA'


def reply(code,output=''):
    return Mock(returncode=code,stdout=output.encode('ascii'))


class AccessTests(unittest.TestCase):
    def setUp(self):
        for name,target,result in (
            ('ps','win_access._powershell',Path('system/powershell.exe')),
            ('run','win_access.subprocess.run',reply(0)),
        ):
            obj=patch(target,return_value=result)
            setattr(self,name,obj.start())
            self.addCleanup(obj.stop)
        win=patch.object(access.sys,'platform','win32')
        win.start()
        self.addCleanup(win.stop)

    def test_network_and_program_scope(self):
        for ip in ['127.0.0.1','8.8.8.8','10.0.0.1;foo','fe80::1','192.168.0.1/24',None]:
            with self.assertRaises(ValueError):
                access._inspect(ip,8765,True,False)
        for port in (0,8764,8775,4210,True,8765.0,'8765'):
            with self.assertRaises(ValueError):
                access._inspect(IP,port,True,False)
        reader=access._inspect(IP,8766,True,False)
        script=access._writer(IP,8766,True,False,PLAN)
        self.assertIn('GetOwnerSid',reader)
        self.assertNotIn('New-NetFirewallRule',reader)
        self.assertNotIn('Remove-NetFirewallRule',script)
        for check in ("LocalPort='8766'","Profile='Private'","Program=$exe",
                      "RemoteAddress='10.20.32.0/22'","InterfaceAlias=$nic.InterfaceAlias",
                      "LocalPort='4210'","RemotePort='4211'","NetworkCategory -ne 'Private'",
                      "LocalAddress=$ip","'Phone','Audio'","Get-Process -Id"):
            self.assertIn(check,script)
        for command in ('Set-NetFirewallProfile','Set-NetConnectionProfile','Set-ExecutionPolicy',
                        'Disable-NetFirewallRule','Stop-Process','Invoke-Expression','-EncodedCommand'):
            self.assertNotIn(command,script+reader+access._PROMPT)

    def test_short_request_and_valid_rule_description(self):
        for want in ['P','A','PA']:
            command=access._writer(IP,8765,True,False,PLAN[:-2]+want)
            self.assertLess(len('-NoLogo -NoProfile -NonInteractive -Command "'+command+'"'),2048)
            self.assertNotIn('"',command)
            self.assertTrue(command.isascii())
            self.assertIn("Description='"+TAG+"'",command)
            self.assertNotIn(" -join '|'",command)
            self.assertNotIn('Remove-NetFirewallRule',command)

    def test_strict_private_scope(self):
        for bad in (PLAN+';',PLAN.replace('22','0'),PLAN.replace(TAG,'A|B'),
                    PLAN.replace('13,22','0,22'),PLAN.replace(SID,"x'"),''):
            with self.assertRaises(ValueError):
                access._writer(IP,8765,True,False,bad)
        with self.assertRaises(ValueError):
            access._writer(IP,8765,False,False,PLAN)
        self.run.return_value=reply(10,PLAN+';bad')
        self.assertIn('HS-50',access.check(IP,8765,True)[0])
        self.run.assert_called_once()

    def test_no_prompt_when_rules_exist_or_profile_disallowed(self):
        for code in (0,1,20,21,22,23,24,25,26,27,28,29,500):
            self.run.reset_mock()
            self.run.return_value=reply(code)
            msg,ok=access.check(IP,8765,True)
            self.assertEqual(ok,code==0)
            self.assertTrue(msg)
            self.run.assert_called_once()
            self.assertNotIn('-Verb RunAs',self.run.call_args.args[0][-1])

    def test_one_request_and_fresh_verification(self):
        self.run.side_effect=[reply(10,PLAN[:-1]),reply(11),reply(0)]
        self.assertTrue(access.check(IP,8766,False)[1])
        check,admin,verify=[c.args[0][-1] for c in self.run.call_args_list]
        self.assertEqual(check,verify)
        self.assertIn("-Verb RunAs",admin)
        self.assertIn("foreach($k in 'Phone')",admin)
        self.assertIn("LocalPort='8766'",admin)
        self.assertNotIn("'Phone','Audio'",admin)

    def test_no_false_success_or_reprompt(self):
        self.run.side_effect=[reply(10,PLAN),reply(11),reply(10,PLAN)]
        msg,ok=access.check(IP,8765,True)
        self.assertFalse(ok)
        self.assertIn('HS-49',msg)
        self.assertEqual(self.run.call_count,3)

    def test_error_codes_remain_distinct(self):
        for code,tag in [(24,'HS-24'),(4400005,'HS-44-5'),(3900087,'HS-39-87'),
                         (4000087,'HS-40-87'),(1,'HS-51')]:
            self.run.side_effect=[reply(10,PLAN),reply(code)]
            msg,ok=access.check(IP,8765,True)
            self.assertFalse(ok)
            self.assertIn(tag,msg)
        self.run.side_effect=subprocess.TimeoutExpired('test',30)
        self.assertIn('HS-46',access.check(IP,8765,True)[0])
        self.run.side_effect=[reply(10,PLAN),subprocess.TimeoutExpired('test',115)]
        self.assertIn('HS-29',access.check(IP,8765,True)[0])

    def test_uninstall_is_explicit_and_scoped(self):
        self.run.side_effect=[reply(10,f"{SID},0,0,{'0'*64},PA"),reply(11),reply(0)]
        msg,ok=access.check(IP,8765,False,remove=True)
        self.assertTrue(ok)
        self.assertIn('silindi',msg)
        command=self.run.call_args_list[1].args[0][-1]
        self.assertIn('Remove-NetFirewallRule -Name $name',command)
        self.assertIn('HomeSound-Auto3-'+SID,command)
        self.assertIn('$old.Group -ne $g',command)
        self.assertNotIn('New-NetFirewallRule',command)

if __name__=='__main__':unittest.main()
