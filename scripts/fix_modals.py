import os
import glob

def fix_modals():
    base_dir = os.path.join(os.path.dirname(__file__), '..', 'app', 'templates')
    html_files = glob.glob(os.path.join(base_dir, '**', '*.html'), recursive=True)
    count = 0
    for f in html_files:
        with open(f, 'r', encoding='utf-8') as file:
            content = file.read()
            
        new_content = content.replace('max-h-[90vh]"', 'max-h-[90vh] m-auto"')
        
        # fix any double m-auto
        new_content = new_content.replace('m-auto m-auto', 'm-auto')
        
        if new_content != content:
            with open(f, 'w', encoding='utf-8') as file:
                file.write(new_content)
            count += 1
            print(f"Fixed {os.path.basename(f)}")
            
    print(f"Fixed modals in {count} files.")

if __name__ == '__main__':
    fix_modals()
