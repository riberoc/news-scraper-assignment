# Using our crawler
In broad lines: 
- move the crawl.py file to the OTP_ASS2 folder
- install dependencies 
- run the crawler 

## Move the crawl.py file
We wrote the crawler with it located in the top level of the file structure. To make sure that it generates all the har, video and image files in the correct folder, move it there again. 

## Install dependencies
The dependencies needed to run the crawler and analysis are in the requirements.txt file. Note that you need to have both Python and Jupyter notebook working to use this project. 

usage: pip install -r requirements.txt

## Run the crawler
To run the crawler, you can use the following : 
- python3 crawl.py -m accept -l [path_to_site_list.csv]
- python3 crawl.py -m reject -l [path_to_site_list.csv]
- python3 crawl.py -m block -l [path_to_site_list.csv]