import os
import glob
import re

def fix_all_modals():
    base_dir = os.path.join(os.path.dirname(__file__), '..', 'app', 'templates')
    html_files = glob.glob(os.path.join(base_dir, '**', '*.html'), recursive=True)
    count = 0
    
    for f in html_files:
        with open(f, 'r', encoding='utf-8') as file:
            lines = file.readlines()
            
        modified = False
        for i in range(1, len(lines)):
            if 'fixed inset-0' in lines[i-1] and 'bg-white' in lines[i] and 'rounded-2xl' in lines[i]:
                # This is a modal inner div
                original_line = lines[i]
                
                # Check and add m-auto
                if 'm-auto' not in lines[i]:
                    lines[i] = lines[i].replace('overflow-hidden', 'overflow-hidden m-auto')
                    
                # Check and add max-h-[90vh]
                if 'max-h-[90vh]' not in lines[i]:
                    lines[i] = lines[i].replace('m-auto', 'max-h-[90vh] m-auto')
                    
                if lines[i] != original_line:
                    modified = True
                    
        if modified:
            with open(f, 'w', encoding='utf-8') as file:
                file.writelines(lines)
            count += 1
            print(f"Fixed {os.path.basename(f)}")
            
    print(f"Fixed modals in {count} files.")

if __name__ == '__main__':
    fix_all_modals()
