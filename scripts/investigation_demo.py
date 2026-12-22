"""Generate two synthetic Robot runs. No live services or customer inputs."""
from pathlib import Path
import subprocess
import sys

# Size, test family, keyword, baseline message, current message.
families = [
    (143, "Sign in", "Create session", None, "HTTP 503 from auth service"),
    (21, "Coupon", "Check basket", "Card declined", "Expected 19.99, received 21.99"),
    (14, "Order", "Start browser", "Browser initialization timed out", "Browser initialization timed out"),
    (7, "Refund", "Refund card", None, "HTTP 429 from card service"),
    (2, "Receipt", "Send receipt", "Mailbox unavailable", "Mailbox unavailable"),
    (9, "Delivery", "Get delivery dates", "Missing rate", None),
    (104, "Search", "Find product", None, None),
]

def generate(folder):
    folder.mkdir(parents=True,exist_ok=False)
    suite=folder/'checkout.robot'
    for index,filename in enumerate(['before.xml','current.xml']):
        tests=['*** Test Cases ***']
        keywords=['*** Keywords ***']
        for n,family,key,old,new in families:
            message=(old,new)[index]
            keywords.extend([key,'    [Arguments]    ${number}','    Verify response    '+ (message or 'OK')+'    ${number}'])
            for i in range(1,n+1):
                tests.extend([f'{family} scenario {i:03}',f'    {key}    {i}'])
        keywords.extend(['Verify response','    [Arguments]    ${result}    ${number}',
            '    IF    $result != "OK"',
            '        Fail    ${result} request_id=${number}',
            '    END'])
        suite.write_text('\n'.join(tests+['']+keywords)+'\n',encoding='utf8')
        p=subprocess.run([sys.executable,'-m','robot','--log','NONE','--report','NONE',
            '--console','none','--output',str(folder/filename),str(suite)],timeout=90)
        assert p.returncode==(46,187)[index],p.returncode

if __name__=='__main__':
    generate(Path(sys.argv[1]))
