K = 32 

def expected(rating, opponent):
    return  1 / (1 + 10 ** ((opponent-rating)/400))

def update_elo(white, black, white_score, k=K):
    change = k*(white_score- expected(white, black))

    return round(white + change), round(black - change) 